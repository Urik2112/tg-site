"""
ClerkDesk: дополнительные команды (шутки, игры, картинки, медиа).
Подключается из bot.py: fun.install(globals(), EXTRA, dp)
"""
import asyncio
import hashlib
import html
import io
import logging
import math
import random
import re
import secrets
import shutil
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import (RemoveBusinessAccountProfilePhoto, SetBusinessAccountBio, SetBusinessAccountName,
                             SetBusinessAccountProfilePhoto)
from aiogram.types import (BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           InputProfilePhotoStatic)

router = Router()
COMMANDS = {}
ctx = SimpleNamespace()
FONTS = Path(__file__).parent / "assets" / "fonts"


def cmd(*names):
    def deco(fn):
        for n in names:
            COMMANDS[n] = fn
        return fn
    return deco


def install(g, extra, dp):
    """g — globals() из bot.py."""
    for k in ("bot", "q", "note", "rm", "send", "edit_own", "spawn", "resend", "TZ"):
        setattr(ctx, k, g[k])
    extra.update(COMMANDS)
    dp.include_router(router)


# ======================================================================
# общие помощники
# ======================================================================

def _ib(text, cb):
    return InlineKeyboardButton(text=text, callback_data=cb)


def _kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=rows)


def esc(s):
    return html.escape(str(s or ""))


def chat_name(m):
    c = m.chat
    return (c.full_name if hasattr(c, "full_name") and c.full_name else c.first_name or c.username or "Собеседник")


def peer_name(m):
    rp = m.reply_to_message
    if rp and rp.from_user:
        return rp.from_user.full_name
    return chat_name(m)


_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d\u2B50\u2B06\u2B07]")


def clean(text):
    return _EMOJI.sub("", text or "").strip()


# ======================================================================
# шуточные команды (всё выдумано, ничего реального)
# ======================================================================

async def play(m, frames, delay=0.9):
    for f in frames:
        try:
            await ctx.edit_own(m, f, parse_mode="HTML")
        except Exception as e:
            if "MESSAGE_ID_INVALID" in str(e) or "message to edit not found" in str(e):
                raise ctx.MsgGone() from None     # сообщение удалено — анимация останавливается
            raise
        await asyncio.sleep(delay)


def bar(p, n=10):
    k = round(p * n)
    return "▰" * k + "▱" * (n - k)


BRAND = "CLERK"


def pbar(pct, n=16):
    k = round(pct / 100 * n)
    return "[" + "▓" * k + "░" * (n - k) + f"] {pct}%"


async def target(m, owner):
    """@username собеседника (ответ на сообщение → чат → база), иначе имя."""
    rp = m.reply_to_message
    uname = rp.from_user.username if rp and rp.from_user else None
    if not uname:
        uname = getattr(m.chat, "username", None)
    if not uname:
        r = await ctx.q("SELECT uname FROM msgs WHERE conn=? AND chat=? AND uid<>? AND uname IS NOT NULL "
                        "ORDER BY ts DESC LIMIT 1", (m.business_connection_id, m.chat.id, owner), one=True)
        uname = r[0] if r else None
    if uname:
        return f'@{esc(uname)}'
    return esc(peer_name(m))


def stage(icon, title, tgt, step, status, pct, lines):
    body = "\n".join(f"• <i>{esc(x)}... OK</i>" if ok else f"• <i>{esc(x)}</i>" for x, ok in lines)
    return (f"{icon} <b>{BRAND} {title}</b>\n──────────────────────\n\n"
            f"<b>Цель:</b> {tgt}\n<b>Статус:</b> <code>{esc(step)} {esc(status)}</code>\n\n"
            f"<code>{pbar(pct)}</code>\n\n{body}")


@cmd("dox")
async def c_dox(m, owner, raw, name):
    t = await target(m, owner)
    frames = [
        stage("🔍", "OSINT // ПОИСК ДАННЫХ", t, "[1/3]", "Узнаём информацию по базам...", 25,
              [("Поиск цифрового следа и открытых реестров", 1), ("Запрос привязанных профилей и логов", 1)]),
        stage("⚡", "OSINT // ВЕРИФИКАЦИЯ", t, "[2/3]", "Проверяем данные и адреса...", 65,
              [("Сверка геолокации, провайдера и координат", 1), ("Идентификация родственников и номеров", 1)]),
        stage("📦", "OSINT // СЖАТИЕ", t, "[3/3]", "Сжимаем и дешифруем архив...", 100,
              [("Компрессия персонального досье", 1), ("Финальная дешифровка отчёта", 1)]),
    ]
    await play(m, frames, 1.4)
    rows = [("📍", "Город"), ("🏠", "Улица"), ("🚪", "Дом"), ("🛋", "Квартира"), ("📱", "Номер телефона"),
            ("🏫", "Школа"), ("👥", "Контакты"), ("👩", "Номер мамы"), ("👨", "Номер папы"),
            ("👵", "Номер бабушки"), ("👴", "Номер дедушки")]
    body = "\n".join(f"{e} <b>{k}:</b> сам знаешь" for e, k in rows)
    await ctx.edit_own(m, (
        "💀 <b>ДОКС УСПЕШНО ЗАВЕРШЁН</b>\n──────────────────────\n\n"
        f"<blockquote><b>Досье на:</b> {t}\n\n{body}</blockquote>\n\n"
        "⚡ <i>Информация зафиксирована. Бойся.</i>"), parse_mode="HTML")


@cmd("snos")
async def c_snos(m, owner, raw, name):
    t = await target(m, owner)
    T = "BAN PROTOCOL v4.2"
    frames = [
        stage("🔥", T, t, "[1/5]", "Инициализация процесса сноса...", 0,
              [("Запрос прав супервайзера Telegram", 1)]),
        stage("🔥", T, t, "[2/5]", "Перехват интернет-сессий и IP...", 20,
              [("Поиск активных сессий устройств", 1), ("Захват IP-адресов целевого аккаунта", 1)]),
        stage("🔥", T, t, "[3/5]", "Массовая отправка TOS-жалоб...", 45,
              [("Подача репортов в SpamBot (500/500)", 1), ("Блокировка связных сессий Telegram Cloud", 1)]),
        stage("🔥", T, t, "[4/5]", "Аннулирование токенов 2FA...", 75,
              [("Сброс двухфакторной аутентификации", 1), ("Уничтожение данных в базе данных Telegram", 1)]),
        stage("🔥", T, t, "[5/5]", "Финализация сноса аккаунта...", 100,
              [("Состояние: DELETED / PERMANENTLY BANNED", 0)]),
    ]
    await play(m, frames, 1.6)
    await ctx.edit_own(m, (
        "💥 <b>АККАУНТ УСПЕШНО СНЕСЁН</b>\n──────────────────────\n\n"
        f"<blockquote><b>Цель:</b> {t}\n<b>Причина:</b> Нарушение правил Telegram (TOS Ban)\n"
        "<b>Статус:</b> <code>Deleted Account [BANNED]</code></blockquote>\n\n"
        f"⚡ <i>Снос аккаунта выполнен сервером {BRAND} System.</i>"), parse_mode="HTML")


@cmd("agro")
async def c_agro(m, owner, raw, name):
    why = random.choice(["ЧАЙ ОСТЫЛ ДО КОМНАТНОЙ ТЕМПЕРАТУРЫ", "НОСОК ОПЯТЬ УБЕЖАЛ ОТ ПАРЫ",
                         "ЗАРЯДКА НЕ ДОТЯГИВАЕТСЯ ДО РОЗЕТКИ НА 3 САНТИМЕТРА", "ПЕЧЕНЬЕ СЛОМАЛОСЬ ПОПОЛАМ",
                         "WI-FI ПОКАЗЫВАЕТ ПОЛНЫЕ ДЕЛЕНИЯ, А ИНТЕРНЕТА НЕТ"])
    await play(m, ["😐 <b>Спокойствие…</b>", "😠 <b>Я ЗЛЮСЬ</b>", "😡 <b>Я ОЧЕНЬ ЗЛОЙ</b>",
                   f"🤬 <b>{why}</b>", "💥 <b>АГРО-РЕЖИМ ВКЛЮЧЁН</b>"], 0.9)
    await ctx.edit_own(m, "😌 <b>…ладно, остыл</b>\n<i>Шутка. Всё хорошо</i>", parse_mode="HTML")


@cmd("troll")
async def c_troll(m, owner, raw, name):
    end = random.choice(["Проблема? Нет проблемы.", "Это не баг, это фича.", "Я просто пошутил. Наверное.",
                         "Ты сейчас что-то нажал? Я ничего не делал.", "Всё по плану. Моему."])
    await play(m, ["🧌", "🧌 <b>Проблема?</b>", "🧌 <b>Проблема?</b> Нет?"], 0.9)
    await ctx.edit_own(m, f"🧌 <b>{end}</b>", parse_mode="HTML")


# ======================================================================
# профиль и снятие мутов
# ======================================================================

@cmd("card")
async def c_card(m, owner, raw, name):
    bc, chat = m.business_connection_id, m.chat.id
    tot = await ctx.q("SELECT COUNT(*), COALESCE(SUM(CASE WHEN uid=? THEN 1 ELSE 0 END),0), "
                      "COALESCE(SUM(deleted),0), MIN(ts) FROM msgs WHERE conn=? AND chat=?", (owner, bc, chat), one=True)
    last = await ctx.q("SELECT name, uname FROM msgs WHERE conn=? AND chat=? AND uid<>? ORDER BY ts DESC LIMIT 1",
                       (bc, chat, owner), one=True)
    mu = await ctx.q("SELECT mode, until_ts, left_n FROM bmute WHERE conn=? AND chat=?", (bc, chat), one=True)
    clone = await ctx.q("SELECT 1 FROM flags WHERE conn=? AND chat=? AND flag='clone'", (bc, chat), one=True)
    nm = (last[0] if last and last[0] else None) or chat_name(m)
    un = (last[1] if last and last[1] else None) or getattr(m.chat, "username", None)
    cnt, mine, dele, first = (tot or (0, 0, 0, None))
    if mu:
        mode, until, left = mu
        if mode == "warn":
            mode_s = f"предупреждение, осталось {left} сообщ."
        elif until:
            mode_s = "мут до " + time.strftime("%d.%m %H:%M", time.localtime(until))
        else:
            mode_s = "мут навсегда"
    else:
        mode_s = "нет"
    first_s = "—"
    if first:
        from datetime import datetime
        first_s = datetime.fromtimestamp(first, ctx.TZ).strftime("%d.%m.%Y")
    text = (f"👤 <b>Профиль собеседника</b>\n──────────────\n"
            f"<b>Имя:</b> {esc(nm)}\n<b>Username:</b> {('@' + esc(un)) if un else '—'}\n<b>ID:</b> <code>{chat}</code>\n\n"
            f"<b>В архиве с:</b> {first_s}\n<b>Сообщений:</b> {cnt} (его {cnt - mine}, твоих {mine})\n"
            f"<b>Удалённых:</b> {dele}\n<b>Мут:</b> {mode_s}\n<b>Повтор за ним:</b> {'включён' if clone else 'выключен'}")
    await ctx.rm(bc, m.message_id)
    await ctx.bot.send_message(owner, text, parse_mode="HTML")


# ======================================================================
# .profile — скопировать профиль собеседника себе, .unprofile — вернуть своё
# ======================================================================

RIGHTS_HINT = ("Нет прав на изменение профиля. Включи их: Настройки → Telegram для бизнеса → Чат-боты → бот → "
               "имя, фото, описание профиля.")


async def fetch_profile(uid, fallback_chat=None):
    """Имя, био и фото аккаунта. Если getChat недоступен — берём имя из объекта чата и фото из аватарок."""
    first = last = bio = ""
    photo = None
    try:
        ci = await ctx.bot.get_chat(uid)
        first, last, bio = ci.first_name or "", ci.last_name or "", ci.bio or ""
        if ci.photo:
            photo = (await ctx.bot.download(ci.photo.big_file_id)).getvalue()
    except Exception as e:
        logging.info("get_chat(%s) failed: %s", uid, e)
        if fallback_chat is not None:
            first, last = fallback_chat.first_name or "", fallback_chat.last_name or ""
    if photo is None:
        try:
            ph = await ctx.bot.get_user_profile_photos(uid, limit=1)
            if ph.total_count and ph.photos:
                photo = (await ctx.bot.download(ph.photos[0][-1].file_id)).getvalue()
        except Exception as e:
            logging.info("profile photo unavailable: %s", e)
    return dict(first=first, last=last, bio=bio, photo=photo)


async def apply_profile(bc, p):
    """Применяет имя, био и фото к аккаунту владельца. Возвращает список строк-результатов и флаг ошибки прав."""
    done, fail, rights = [], [], False

    async def step(label, coro):
        nonlocal rights
        try:
            await coro
            done.append(label)
        except Exception as e:
            logging.warning("profile %s failed: %s", label, e)
            fail.append(label)
            if "right" in str(e).lower() or "not enough" in str(e).lower() or "BOT_" in str(e):
                rights = True

    if p["first"]:
        await step("имя", ctx.bot(SetBusinessAccountName(business_connection_id=bc, first_name=p["first"][:64],
                                                         last_name=(p["last"] or None) and p["last"][:64])))
    await step("описание", ctx.bot(SetBusinessAccountBio(business_connection_id=bc, bio=(p["bio"] or "")[:140] or None)))
    if p["photo"]:
        await step("фото", ctx.bot(SetBusinessAccountProfilePhoto(
            business_connection_id=bc,
            photo=InputProfilePhotoStatic(photo=BufferedInputFile(p["photo"], "profile.jpg")))))
    else:
        await step("фото", ctx.bot(RemoveBusinessAccountProfilePhoto(business_connection_id=bc)))
    return done, fail, rights


@cmd("profile")
async def c_profile(m, owner, raw, name):
    bc = m.business_connection_id
    await ctx.rm(bc, m.message_id)
    rp = m.reply_to_message
    uid = rp.from_user.id if rp and rp.from_user else m.chat.id
    src = await fetch_profile(uid, m.chat)
    if not src["first"]:
        return await ctx.note(owner, ".profile: не удалось получить профиль собеседника")
    # оригинал сохраняем один раз, чтобы повторный .profile его не затёр
    have = await ctx.q("SELECT 1 FROM profbak WHERE owner=?", (owner,), one=True)
    if not have:
        me = await fetch_profile(owner)
        await ctx.q("INSERT INTO profbak(owner, fname, lname, bio, photo, ts) VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                    (owner, me["first"], me["last"], me["bio"], me["photo"], int(time.time())))
    done, fail, rights = await apply_profile(bc, src)
    msg = "👤 Профиль скопирован: " + (", ".join(done) or "ничего") + "."
    if not src["photo"]:
        msg += " У собеседника нет доступного фото — своё фото убрано."
    if fail:
        msg += "\nНе удалось: " + ", ".join(fail) + "."
    if rights:
        msg += "\n" + RIGHTS_HINT
    msg += "\nВернуть своё: .unprofile"
    await ctx.note(owner, msg)


@cmd("unprofile")
async def c_unprofile(m, owner, raw, name):
    bc = m.business_connection_id
    await ctx.rm(bc, m.message_id)
    r = await ctx.q("SELECT fname, lname, bio, photo FROM profbak WHERE owner=?", (owner,), one=True)
    if not r:
        return await ctx.note(owner, "Сохранённого профиля нет: .profile ещё не использовался")
    done, fail, rights = await apply_profile(bc, dict(first=r[0], last=r[1], bio=r[2], photo=r[3]))
    if not fail:
        await ctx.q("DELETE FROM profbak WHERE owner=?", (owner,))
    msg = "👤 Свой профиль возвращён: " + (", ".join(done) or "ничего") + "."
    if fail:
        msg += "\nНе удалось: " + ", ".join(fail) + ". Копия сохранена, повтори .unprofile."
    if rights:
        msg += "\n" + RIGHTS_HINT
    await ctx.note(owner, msg)


@cmd("nomute")
async def c_nomute(m, owner, raw, name):
    """.nomute — режим «пишет бот»: ваши сообщения в этом чате удаляются и отправляются ботом.
    .nomute текст — отправить один раз от бота."""
    bc, chat = m.business_connection_id, m.chat.id
    await ctx.rm(bc, m.message_id)
    if raw:
        try:
            sent = await ctx.bot.send_message(chat, raw, business_connection_id=bc)
            await ctx.remember(bc, chat, owner, sent, raw)
        except Exception as e:
            await ctx.note(owner, "Бот не смог отправить сообщение: " + str(e)[:200])
        return
    on = await ctx.q("SELECT 1 FROM flags WHERE conn=? AND chat=? AND flag='proxy'", (bc, chat), one=True)
    if on:
        await ctx.q("DELETE FROM flags WHERE conn=? AND chat=? AND flag='proxy'", (bc, chat))
        return await ctx.note(owner, "Отправка через бота в этом чате выключена")
    await ctx.q("INSERT INTO flags VALUES(?,?,'proxy') ON CONFLICT DO NOTHING", (bc, chat))
    await ctx.note(owner, "Отправка через бота в этом чате включена: ваши текстовые сообщения будут удаляться "
                          "и отправляться ботом. Выключить: .nomute")


# ======================================================================
# картинки
# ======================================================================

@lru_cache(maxsize=64)
def font(weight, size):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONTS / f"Inter-{weight}.otf"), int(size))


@lru_cache(maxsize=32)
def serif(size, bold=True):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONTS / ("DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf")), int(size))


def wrap(d, text, fnt, max_w):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split(" "):
            while d.textlength(w, font=fnt) > max_w and len(w) > 1:  # слишком длинное слово
                k = len(w)
                while k > 1 and d.textlength(w[:k], font=fnt) > max_w:
                    k -= 1
                if cur:
                    lines.append(cur)
                    cur = ""
                lines.append(w[:k])
                w = w[k:]
            t = (cur + " " + w).strip()
            if d.textlength(t, font=fnt) <= max_w or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def to_jpeg(img, q=90):
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=q)
    return out.getvalue()


def to_png(img):
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def open_img(data):
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    return im.convert("RGB")


def initial_avatar(name, size=256):
    from PIL import Image, ImageDraw
    pal = [(255, 126, 107), (255, 181, 71), (158, 128, 255), (72, 198, 142), (86, 172, 255), (255, 112, 171)]
    col = pal[int(hashlib.md5(name.encode()).hexdigest(), 16) % len(pal)]
    im = Image.new("RGB", (size, size), col)
    d = ImageDraw.Draw(im)
    ch = (clean(name)[:1] or "?").upper()
    d.text((size / 2, size / 2), ch, font=font("Bold", size * 0.5), fill="white", anchor="mm")
    return im


async def user_avatar(uid, name):
    try:
        ph = await ctx.bot.get_user_profile_photos(uid, limit=1)
        if ph.total_count and ph.photos:
            buf = await ctx.bot.download(ph.photos[0][-1].file_id)
            return open_img(buf.getvalue())
    except Exception as e:
        logging.info("avatar unavailable: %s", e)
    return None


async def get_image(m, avatar=False):
    """Картинка из сообщения, на которое ответили. avatar=True — иначе аватарка собеседника или инициалы."""
    rp = m.reply_to_message
    fid = None
    if rp:
        if rp.photo:
            fid = rp.photo[-1].file_id
        elif rp.sticker and not rp.sticker.is_animated and not rp.sticker.is_video:
            fid = rp.sticker.file_id
        elif rp.document and (rp.document.mime_type or "").startswith("image/"):
            fid = rp.document.file_id
        elif rp.video and rp.video.thumbnail:
            fid = rp.video.thumbnail.file_id
    if fid:
        buf = await ctx.bot.download(fid)
        return await asyncio.to_thread(open_img, buf.getvalue())
    if avatar:
        uid = rp.from_user.id if rp and rp.from_user else m.chat.id
        nm = peer_name(m)
        return (await user_avatar(uid, nm)) or initial_avatar(nm)
    return None


async def push_photo(m, owner, data, fname="image.jpg"):
    await ctx.rm(m.business_connection_id, m.message_id)
    await ctx.bot.send_photo(m.chat.id, BufferedInputFile(data, fname), business_connection_id=m.business_connection_id)


NEED_PHOTO = "Ответь командой .{} на сообщение с фото"


def fit_width(img, lo=600, hi=1000):
    from PIL import Image
    w, h = img.size
    t = hi if w > hi else lo if w < lo else w
    return img if t == w else img.resize((t, max(1, round(h * t / w))), Image.LANCZOS)


# ---- .mem ----
def make_mem(img, top, bottom):
    from PIL import ImageDraw
    img = fit_width(img).copy()
    d = ImageDraw.Draw(img)
    W, H = img.size

    def block(text, at_top):
        text = clean(text).upper()
        if not text:
            return
        size = int(W / 9)
        while size > 16:
            f = font("ExtraBold", size)
            lines = wrap(d, text, f, W * 0.94)
            if len(lines) <= 3 and all(d.textlength(x, font=f) <= W * 0.96 for x in lines):
                break
            size -= 3
        f = font("ExtraBold", size)
        lines = wrap(d, text, f, W * 0.94)
        lh = size * 1.12
        y = 10 if at_top else H - 10 - lh * len(lines)
        for i, line in enumerate(lines):
            d.text((W / 2, y + i * lh), line, font=f, fill="white", stroke_width=max(2, size // 10),
                   stroke_fill="black", anchor="ma")
    block(top, True)
    block(bottom, False)
    return img


@cmd("mem")
async def c_mem(m, owner, raw, name):
    img = await get_image(m)
    if not img:
        return await ctx.note(owner, NEED_PHOTO.format("mem") + ". Формат: .mem верх | низ")
    top, _, bottom = raw.partition("|")
    if not (top.strip() or bottom.strip()):
        return await ctx.note(owner, "Формат: .mem верхний текст | нижний текст")
    out = await asyncio.to_thread(lambda: to_jpeg(make_mem(img, top, bottom)))
    await push_photo(m, owner, out, "mem.jpg")


# ---- .text ----
PALETTES = [((255, 94, 98), (255, 195, 113)), ((106, 17, 203), (37, 117, 252)), ((17, 153, 142), (56, 239, 125)),
            ((252, 74, 26), (247, 183, 51)), ((0, 198, 255), (0, 114, 255)), ((236, 64, 122), (126, 87, 194)),
            ((30, 30, 46), (84, 61, 130))]


def make_text_card(text):
    from PIL import Image, ImageDraw, ImageOps
    W, pad = 1080, 90
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    size = 130
    while size > 28:
        f = font("ExtraBold", size)
        lines = wrap(probe, text, f, W - 2 * pad)
        if len(lines) * size * 1.2 <= 900:
            break
        size -= 4
    f = font("ExtraBold", size)
    lines = wrap(probe, text, f, W - 2 * pad)
    lh = size * 1.2
    H = int(max(W * 0.6, lh * len(lines) + 2 * pad))
    c1, c2 = random.choice(PALETTES)
    grad = Image.linear_gradient("L").resize((W, H))
    img = ImageOps.colorize(grad, black=c1, white=c2).convert("RGBA")
    d = ImageDraw.Draw(img)
    y = (H - lh * len(lines)) / 2 + lh / 2
    for line in lines:
        d.text((W / 2 + 3, y + 4), line, font=f, fill=(0, 0, 0, 70), anchor="mm")
        d.text((W / 2, y), line, font=f, fill="white", anchor="mm")
        y += lh
    return img.convert("RGB")


@cmd("text")
async def c_text(m, owner, raw, name):
    rp = m.reply_to_message
    text = clean(raw or (rp and (rp.text or rp.caption)) or "")
    if not text:
        return await ctx.note(owner, "Формат: .text твой текст (или ответом на сообщение с текстом)")
    out = await asyncio.to_thread(lambda: to_jpeg(make_text_card(text[:600])))
    await push_photo(m, owner, out, "text.jpg")


# ---- .wanted ----
def make_wanted(img, name, reason, reward):
    from PIL import Image, ImageDraw, ImageEnhance, ImageOps
    W, H = 900, 1250
    paper = Image.new("RGB", (W, H), (226, 200, 150))
    d = ImageDraw.Draw(paper)
    for _ in range(2500):  # «зерно» бумаги
        x, y = random.randrange(W), random.randrange(H)
        k = random.randint(-14, 8)
        d.point((x, y), fill=(226 + k, 200 + k, 150 + k))
    brown = (70, 42, 20)
    d.rectangle([22, 22, W - 22, H - 22], outline=brown, width=8)
    d.rectangle([40, 40, W - 40, H - 40], outline=brown, width=3)
    d.text((W / 2, 130), "WANTED", font=serif(138), fill=brown, anchor="mm")
    d.text((W / 2, 235), "РАЗЫСКИВАЕТСЯ", font=serif(40), fill=brown, anchor="mm")
    ph = ImageOps.fit(img, (640, 640), Image.LANCZOS)
    ph = ImageOps.colorize(ImageOps.autocontrast(ImageOps.grayscale(ph)), (35, 22, 10), (240, 222, 178))
    ph = ImageEnhance.Contrast(ph).enhance(1.15)
    x0, y0 = (W - 640) // 2, 280
    d.rectangle([x0 - 12, y0 - 12, x0 + 652, y0 + 652], fill=brown)
    paper.paste(ph, (x0, y0))
    nm = clean(name).upper() or "НЕИЗВЕСТНЫЙ"
    size = 76
    while size > 26 and d.textlength(nm, font=serif(size)) > W - 140:
        size -= 3
    d.text((W / 2, 995), nm, font=serif(size), fill=brown, anchor="mm")
    d.text((W / 2, 1062), clean(reason), font=serif(30, False), fill=brown, anchor="mm")
    d.text((W / 2, 1130), f"НАГРАДА: ${reward:,}".replace(",", " "), font=serif(54), fill=(120, 20, 10), anchor="mm")
    return paper


@cmd("wanted")
async def c_wanted(m, owner, raw, name):
    img = await get_image(m, avatar=True)
    nm, _, reason = raw.partition("|")
    nm = nm.strip() or peer_name(m)
    reason = reason.strip() or random.choice(["за кражу сердец", "за слишком долгое «щас отвечу»",
                                              "за опасно хорошее настроение", "за подозрительно красивый аватар"])
    reward = random.choice([1_000, 50_000, 1_000_000, 10_000_000])
    out = await asyncio.to_thread(lambda: to_jpeg(make_wanted(img, nm, reason, reward)))
    await push_photo(m, owner, out, "wanted.jpg")


# ---- .dem ----
def make_dem(img, title, sub):
    from PIL import Image, ImageDraw
    W = 900
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    iw = 700
    h = max(200, min(560, round(img.height * iw / img.width)))
    pic = img.resize((iw, h), Image.LANCZOS)
    size = 72
    while size > 28:
        tl = wrap(probe, clean(title), serif(size), W - 100)
        if len(tl) <= 2:
            break
        size -= 4
    tl = wrap(probe, clean(title), serif(size), W - 100)
    sl = wrap(probe, clean(sub), serif(34, False), W - 120) if clean(sub) else []
    H = 60 + h + 24 + 50 + int(size * 1.25) * len(tl) + (len(sl) * 44 + 12) + 50
    out = Image.new("RGB", (W, H), "black")
    d = ImageDraw.Draw(out)
    x0, y0 = (W - iw) // 2, 60
    d.rectangle([x0 - 8, y0 - 8, x0 + iw + 7, y0 + h + 7], outline="white", width=3)
    out.paste(pic, (x0, y0))
    y = y0 + h + 24 + 50
    for t in tl:
        d.text((W / 2, y), t, font=serif(size), fill="white", anchor="mm")
        y += int(size * 1.25)
    y += 12
    for s in sl:
        d.text((W / 2, y + 12), s, font=serif(34, False), fill=(205, 205, 205), anchor="mm")
        y += 44
    return out


@cmd("dem")
async def c_dem(m, owner, raw, name):
    img = await get_image(m)
    if not img:
        return await ctx.note(owner, NEED_PHOTO.format("dem") + ". Формат: .dem заголовок | подпись")
    title, _, sub = raw.partition("|")
    if not clean(title):
        return await ctx.note(owner, "Формат: .dem заголовок | подпись")
    out = await asyncio.to_thread(lambda: to_jpeg(make_dem(img, title, sub)))
    await push_photo(m, owner, out, "dem.jpg")


# ---- .art ----
def make_art(img, style):
    import numpy as np
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    img = img.copy()
    img.thumbnail((1280, 1280))
    if style == "sketch":
        g = ImageOps.grayscale(img)
        blur = ImageOps.invert(g).filter(ImageFilter.GaussianBlur(max(img.size) / 60))
        a = np.asarray(g, dtype=np.float32)
        b = np.asarray(blur, dtype=np.float32)
        res = np.minimum(255, a * 255 / (255 - b + 1))
        return Image.fromarray(res.astype("uint8")).convert("RGB")
    if style == "neon":
        e = ImageOps.autocontrast(ImageOps.grayscale(img.filter(ImageFilter.FIND_EDGES)), cutoff=2)
        return ImageOps.colorize(e, black=(6, 6, 24), white=(0, 255, 210), mid=(190, 0, 255))
    if style == "poster":
        im = ImageOps.posterize(img, 3)
        return ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.7)).enhance(1.2)
    # pop-art 2x2
    S = 440
    g = ImageOps.autocontrast(ImageOps.grayscale(ImageOps.fit(img, (S, S), Image.LANCZOS)))
    g = ImageOps.posterize(g.convert("RGB"), 2).convert("L")
    pals = [((20, 20, 60), (255, 220, 0), (255, 60, 90)), ((10, 40, 20), (0, 220, 180), (255, 120, 0)),
            ((60, 0, 60), (255, 240, 120), (0, 160, 255)), ((30, 10, 0), (255, 255, 255), (255, 70, 0))]
    out = Image.new("RGB", (S * 2, S * 2))
    for i, (bk, wh, mid) in enumerate(pals):
        out.paste(ImageOps.colorize(g, black=bk, white=wh, mid=mid), ((i % 2) * S, (i // 2) * S))
    return out


@cmd("art")
async def c_art(m, owner, raw, name):
    img = await get_image(m)
    if not img:
        return await ctx.note(owner, NEED_PHOTO.format("art") + ". Стили: pop, sketch, neon, poster")
    style = raw.lower().strip() or "pop"
    if style not in ("pop", "sketch", "neon", "poster"):
        return await ctx.note(owner, "Стили .art: pop, sketch, neon, poster")
    out = await asyncio.to_thread(lambda: to_jpeg(make_art(img, style)))
    await push_photo(m, owner, out, "art.jpg")


# ---- .mosa ----
@cmd("mosa")
async def c_mosa(m, owner, raw, name):
    img = await get_image(m)
    if not img:
        return await ctx.note(owner, NEED_PHOTO.format("mosa") + ". Формат: .mosa 24")
    n = int(raw) if raw.strip().isdigit() else 24
    n = max(4, min(n, 128))

    def work():
        from PIL import Image
        im = img.copy()
        im.thumbnail((1280, 1280))
        w, h = im.size
        small = im.resize((max(1, w // n), max(1, h // n)), Image.BOX)
        return to_jpeg(small.resize((w, h), Image.NEAREST))
    await push_photo(m, owner, await asyncio.to_thread(work), "mosa.jpg")


# ---- .pet ----
def make_pet(img):
    from PIL import Image, ImageDraw, ImageOps
    S, base = 256, 128
    face = ImageOps.fit(img, (base, base), Image.LANCZOS)
    mask = Image.new("L", (base, base), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, base - 1, base - 1], fill=255)
    frames = []
    N = 10
    for i in range(N):
        sq = abs(math.sin(math.pi * i / N))           # 0..1..0
        w = int(base * (1 + 0.12 * sq))
        h = int(base * (1 - 0.20 * sq))
        f = face.resize((w, h), Image.LANCZOS)
        mk = mask.resize((w, h), Image.LANCZOS)
        fr = Image.new("RGB", (S, S), (244, 241, 255))
        fx, fy = (S - w) // 2, S - 22 - h
        fr.paste(f, (fx, fy), mk)
        d = ImageDraw.Draw(fr)
        hy = fy - 46 + int(34 * sq)                    # рука гладит сверху
        skin, edge = (255, 214, 170), (205, 150, 105)
        d.rounded_rectangle([S / 2 - 56, hy, S / 2 + 56, hy + 56], radius=26, fill=skin, outline=edge, width=3)
        d.ellipse([S / 2 - 76, hy + 14, S / 2 - 38, hy + 50], fill=skin, outline=edge, width=3)
        d.rounded_rectangle([S / 2 - 50, hy + 4, S / 2 + 50, hy + 52], radius=24, fill=skin)
        for k in (-30, -10, 10, 30):
            d.line([S / 2 + k, hy + 36, S / 2 + k, hy + 52], fill=edge, width=2)
        frames.append(fr.convert("P", palette=Image.ADAPTIVE, colors=128))
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=70, loop=0, disposal=2)
    return out.getvalue()


@cmd("pet")
async def c_pet(m, owner, raw, name):
    img = await get_image(m, avatar=True)
    gif = await asyncio.to_thread(make_pet, img)
    await ctx.rm(m.business_connection_id, m.message_id)
    await ctx.bot.send_animation(m.chat.id, BufferedInputFile(gif, "pet.gif"),
                                 business_connection_id=m.business_connection_id)


# ---- .quote / .fake ----
NAME_COL = [(255, 126, 107), (255, 181, 71), (158, 128, 255), (72, 198, 142), (86, 172, 255), (255, 112, 171),
            (77, 208, 225)]


def make_quote_card(name, uname, text, avatar, mark=None):
    from PIL import Image, ImageDraw, ImageOps
    W, M, P, av = 1200, 48, 56, 120
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    f_name, f_user, f_txt = font("Bold", 50), font("Medium", 38), font("Medium", 58)
    lines = wrap(probe, "«" + text + "»", f_txt, W - 2 * M - 2 * P)
    lh = 78
    H = max(M + P + av + 56 + lh * len(lines) + P + M, 560)
    im = Image.new("RGB", (W, H), (15, 22, 31))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([M, M, W - M, H - M], radius=44, fill=(11, 16, 24), outline=(34, 46, 62), width=2)
    a = ImageOps.fit(avatar, (av, av), Image.LANCZOS)
    mk = Image.new("L", (av * 4, av * 4), 0)
    ImageDraw.Draw(mk).ellipse([0, 0, av * 4 - 1, av * 4 - 1], fill=255)
    im.paste(a, (M + P, M + P), mk.resize((av, av), Image.LANCZOS))
    tx = M + P + av + 34
    cy = M + P + av // 2
    if uname:
        d.text((tx, cy - 24), name, font=f_name, fill=(240, 244, 250), anchor="lm")
        d.text((tx, cy + 32), "@" + uname, font=f_user, fill=(118, 138, 165), anchor="lm")
    else:
        d.text((tx, cy), name, font=f_name, fill=(240, 244, 250), anchor="lm")
    y = M + P + av + 56 + lh // 2
    for line in lines:
        d.text((M + P, y), line, font=f_txt, fill=(232, 238, 246), anchor="lm")
        y += lh
    if mark:
        d.text((W - M - 30, H - M - 24), mark, font=font("Medium", 22), fill=(72, 88, 108), anchor="rm")
    return im


async def peer_identity(m, owner):
    """(uid, имя, username) автора сообщения, на которое ответили, иначе собеседника."""
    rp = m.reply_to_message
    if rp and rp.from_user:
        u = rp.from_user
        uid, nm, un = u.id, u.full_name, u.username
    else:
        uid, nm, un = m.chat.id, chat_name(m), getattr(m.chat, "username", None)
    if not un:
        r = await ctx.q("SELECT uname FROM msgs WHERE conn=? AND chat=? AND uid=? AND uname IS NOT NULL "
                        "ORDER BY ts DESC LIMIT 1", (m.business_connection_id, m.chat.id, uid), one=True)
        un = r[0] if r else None
    return uid, nm, un


@cmd("quote")
async def c_quote(m, owner, raw, name):
    rp = m.reply_to_message
    text = clean((rp.text or rp.caption) if rp else "")
    if not text:
        await ctx.rm(m.business_connection_id, m.message_id)
        return await ctx.bot.send_message(
            owner, "❓ <b>Как пользоваться</b>\n\n<blockquote><code>.quote</code>\n"
                   "<i>Ответь .quote на сообщение с текстом — получится картинка-цитата</i></blockquote>",
            parse_mode="HTML")
    uid, nm, un = await peer_identity(m, owner)
    av = (await user_avatar(uid, nm)) or initial_avatar(nm)
    out = await asyncio.to_thread(lambda: to_png(make_quote_card(nm, un, text[:700], av)))
    await push_photo(m, owner, out, "quote.png")


@cmd("fake")
async def c_fake(m, owner, raw, name):
    nm, sep, text = raw.partition("|")
    if sep and len(nm.strip()) <= 32 and "\n" not in nm.strip():      # старый формат: .fake Имя | текст
        nm, text = clean(nm), clean(text)
        uid, un = None, None
    else:
        text = clean(raw)
        uid, nm, un = await peer_identity(m, owner)
    if not text or not nm:
        await ctx.rm(m.business_connection_id, m.message_id)
        return await ctx.bot.send_message(
            owner, "❓ <b>Как пользоваться</b>\n\n<blockquote><code>.fake текст</code>\n"
                   "<i>Картинка-цитата от имени собеседника с твоим текстом. Ответом на сообщение — от имени его автора. "
                   "Другое имя: .fake Имя | текст</i></blockquote>", parse_mode="HTML")
    av = ((await user_avatar(uid, nm)) if uid else None) or initial_avatar(nm)
    out = await asyncio.to_thread(lambda: to_png(make_quote_card(nm, un, text[:700], av, mark="fake · ClerkDesk")))
    await push_photo(m, owner, out, "fake.png")


# ======================================================================
# .stat — картинка со статистикой переписки за 7 дней
# ======================================================================

WD = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
MON = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
       "ноября", "декабря"]
STOP = set("""что как это так все его она они для или есть было когда если только уже еще ещё тебя меня мне тебе нет
там тут чтобы потом даже очень можно просто сейчас этот тоже него были будет чего кто где вот ещё али ага ну да
the and you that with this have for are not but был была были быть при про над под без все всё всех чем тем""".split())


def plural_msg(n):
    if n % 10 == 1 and n % 100 != 11:
        return "сообщение"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "сообщения"
    return "сообщений"


def fmt_dur(sec):
    return f"{int(sec)} с" if sec < 60 else f"{int(sec // 60)} мин" if sec < 3600 else f"{sec / 3600:.1f} ч"


def calc_stats(rows, owner, tz, now, peer):
    from collections import Counter
    from datetime import datetime, timedelta
    rows = sorted(rows, key=lambda r: r[0])
    cnt = Counter()
    hours = [[0, 0] for _ in range(24)]            # [мои, его]
    days = Counter()
    words = Counter()
    resp = {True: [], False: []}
    starters = Counter()
    media = 0
    prev_uid, prev_ts = None, None
    for ts, uid, text, ctype in rows:
        me = uid == owner
        dt = datetime.fromtimestamp(ts, tz)
        cnt[me] += 1
        hours[dt.hour][0 if me else 1] += 1
        days[dt.date()] += 1
        if ctype != "text":
            media += 1
        for w in re.findall(r"[а-яёa-z]{3,}", (text or "").lower()):
            if w not in STOP:
                words[w] += 1
        if prev_ts is None or ts - prev_ts > 6 * 3600:
            starters[me] += 1
        elif (uid == owner) != (prev_uid == owner) and ts - prev_ts <= 6 * 3600:
            resp[me].append(ts - prev_ts)
        prev_uid, prev_ts = uid, ts
    total = cnt[True] + cnt[False]

    def med(v):
        v = sorted(v)
        return v[len(v) // 2]
    faster = None
    if len(resp[True]) >= 3 and len(resp[False]) >= 3:
        a, b = med(resp[True]), med(resp[False])
        faster = ("Ты", a) if a <= b else (peer, b)
    nconv = starters[True] + starters[False]
    first = None
    if nconv:
        first = ("Ты", starters[True]) if starters[True] >= starters[False] else (peer, starters[False])
        first = (first[0], first[1], nconv)
    top_day = max(days.items(), key=lambda kv: kv[1]) if days else None
    peak = max(range(24), key=lambda h: sum(hours[h])) if total else 0
    start = now - timedelta(days=7)
    if start.month == now.month:
        period = f"{start.day}–{now.day} {MON[now.month - 1]}"
    else:
        period = f"{start.day} {MON[start.month - 1]} – {now.day} {MON[now.month - 1]}"
    return dict(total=total, me=cnt[True], them=cnt[False], hours=hours, peak=peak, faster=faster, first=first,
                top_day=(WD[top_day[0].weekday()], top_day[1]) if top_day else None,
                words=[(w, c) for w, c in words.most_common(10) if c >= 2], media=media, period=period, peer=peer)


def ell(d, text, fnt, max_w):
    if d.textlength(text, font=fnt) <= max_w:
        return text
    while len(text) > 1 and d.textlength(text + "…", font=fnt) > max_w:
        text = text[:-1]
    return text + "…"


def make_stat_card(st):
    import numpy as np
    from PIL import Image, ImageDraw
    W, P = 1088, 72
    BLUE, RED = (66, 92, 255), (255, 23, 68)
    GRAY, DIM, WHITE, CARD = (112, 122, 142), (74, 84, 106), (245, 247, 252), (17, 20, 30)
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    f_chip, f_cnt = font("Medium", 30), font("Medium", 26)
    # чипсы слов (раскладка заранее, чтобы знать высоту)
    chips, x, y = [], P, 0
    for w, c in st["words"]:
        tw = probe.textlength(w, font=f_chip) + probe.textlength(str(c), font=f_cnt) + 62
        if x + tw > W - P:
            x, y = P, y + 66
        chips.append((x, y, tw, w, c))
        x += tw + 14
    chips_h = (chips[-1][1] + 54) if chips else 0
    H = 1062 + (60 + chips_h if chips else 0) + 120
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    bg = np.zeros((H, W, 3), np.float32) + np.array([8, 9, 15], np.float32)
    for (cx, cy, r, col) in ((0, 0, 900, (22, 34, 92)), (W, 0, 800, (92, 14, 34))):
        k = np.clip(1 - np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r, 0, 1)[..., None] ** 1.6
        bg += k * (np.array(col, np.float32) - np.array([8, 9, 15], np.float32))
    im = Image.fromarray(np.clip(bg, 0, 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    d.text((P, 84), f"Переписка за 7 дней · {st['period']}", font=font("Medium", 30), fill=GRAY, anchor="lm")
    peer = ell(d, st["peer"], font("ExtraBold", 76), 520)
    d.text((P, 172), "Ты", font=font("ExtraBold", 76), fill=WHITE, anchor="lm")
    x1 = P + d.textlength("Ты ", font=font("ExtraBold", 76))
    d.text((x1, 172), "и", font=font("ExtraBold", 76), fill=DIM, anchor="lm")
    x2 = x1 + d.textlength("и ", font=font("ExtraBold", 76))
    d.text((x2, 172), peer, font=font("ExtraBold", 76), fill=WHITE, anchor="lm")
    n = str(st["total"])
    d.text((P, 278), n, font=font("ExtraBold", 66), fill=WHITE, anchor="lm")
    d.text((P + d.textlength(n, font=font("ExtraBold", 66)) + 16, 286), plural_msg(st["total"]),
           font=font("Medium", 34), fill=GRAY, anchor="lm")
    # полоса
    bw = W - 2 * P
    tot = max(st["total"], 1)
    wm = max(14, min(bw - 14, round((bw - 4) * st["me"] / tot))) if st["me"] and st["them"] else (bw if st["me"] else 0)
    if st["me"] and st["them"]:
        d.rounded_rectangle([P, 333, P + wm, 363], radius=15, fill=BLUE)
        d.rounded_rectangle([P + wm + 4, 333, P + bw, 363], radius=15, fill=RED)
    else:
        d.rounded_rectangle([P, 333, P + bw, 363], radius=15, fill=BLUE if st["me"] else RED)
    pm = round(100 * st["me"] / tot)
    d.ellipse([P, 395, P + 16, 411], fill=BLUE)
    d.text((P + 30, 404), "Ты", font=font("Bold", 30), fill=WHITE, anchor="lm")
    x = P + 30 + d.textlength("Ты ", font=font("Bold", 30))
    d.text((x, 404), str(st["me"]), font=font("Bold", 30), fill=WHITE, anchor="lm")
    d.text((x + d.textlength(str(st["me"]) + " ", font=font("Bold", 30)) + 6, 404), f"{pm}%",
           font=font("Medium", 28), fill=DIM, anchor="lm")
    d.ellipse([W - P - 16, 395, W - P, 411], fill=RED)
    nm2 = ell(d, st["peer"], font("Bold", 30), 200)
    xr = W - P - 30
    d.text((xr, 404), nm2, font=font("Bold", 30), fill=WHITE, anchor="rm")
    xr -= d.textlength(nm2 + " ", font=font("Bold", 30)) + 6
    d.text((xr, 404), str(st["them"]), font=font("Bold", 30), fill=WHITE, anchor="rm")
    xr -= d.textlength(str(st["them"]) + " ", font=font("Bold", 30)) + 6
    d.text((xr, 404), f"{100 - pm}%", font=font("Medium", 28), fill=DIM, anchor="rm")
    # три карточки
    cw, gap, cy0 = (bw - 36) // 3, 18, 460
    cards = []
    fa = st["faster"]
    cards.append(("Отвечает быстрее", fa[0] if fa else "Мало ответов", f"в среднем {fmt_dur(fa[1])}" if fa else "", None))
    fi = st["first"]
    cards.append(("Чаще пишет первым", fi[0] if fi else "—", f"{fi[1]} из {fi[2]} раз" if fi else "",
                  (BLUE if fi and fi[0] == "Ты" else RED) if fi else None))
    td = st["top_day"]
    cards.append(("Самый активный день", td[0] if td else "—", f"{td[1]} {plural_msg(td[1])}" if td else "", None))
    for i, (cap, val, sub, mark) in enumerate(cards):
        x0 = P + i * (cw + gap)
        d.rounded_rectangle([x0, cy0, x0 + cw, cy0 + 195], radius=28, fill=CARD)
        fc = 25
        while fc > 18 and d.textlength(cap, font=font("Medium", fc)) > cw - 40:
            fc -= 1
        d.text((x0 + 26, cy0 + 38), cap, font=font("Medium", fc), fill=GRAY, anchor="lm")
        vx = x0 + 26
        if mark:
            d.rounded_rectangle([vx, cy0 + 84, vx + 6, cy0 + 120], radius=3, fill=mark)
            vx += 20
        fv = 40
        while fv > 24 and d.textlength(val, font=font("ExtraBold", fv)) > x0 + cw - 20 - vx:
            fv -= 1
        d.text((vx, cy0 + 100), ell(d, val, font("ExtraBold", fv), x0 + cw - 20 - vx), font=font("ExtraBold", fv),
               fill=WHITE, anchor="lm")
        if sub:
            d.text((x0 + 26, cy0 + 154), ell(d, sub, font("Medium", 26), cw - 40), font=font("Medium", 26),
                   fill=GRAY, anchor="lm")
    # график по часам
    gy = 683
    d.rounded_rectangle([P, gy, W - P, gy + 297], radius=32, fill=CARD)
    d.text((P + 28, gy + 42), "Когда вы общаетесь", font=font("Bold", 32), fill=WHITE, anchor="lm")
    d.text((W - P - 28, gy + 42), f"пик в {st['peak']:02d}:00", font=font("Medium", 27), fill=GRAY, anchor="rm")
    base, top, hmax = gy + 242, gy + 84, max((a + b for a, b in st["hours"]), default=1) or 1
    x0, x1_ = P + 32, W - P - 32
    slot = (x1_ - x0) / 24
    d.line([x0, base + 2, x1_, base + 2], fill=(34, 38, 52), width=2)
    for h, (a, b) in enumerate(st["hours"]):
        bx = x0 + h * slot + slot * 0.12
        bwid = slot * 0.76
        full = (base - top) * (a + b) / hmax
        if a + b:
            ha, hb = full * a / (a + b), full * b / (a + b)
            if a:
                d.rounded_rectangle([bx, base - max(ha, 6), bx + bwid, base], radius=5, fill=BLUE)
            if b:
                d.rounded_rectangle([bx, base - ha - max(hb, 6) - (2 if a else 0), bx + bwid, base - ha - (2 if a else 0)],
                                    radius=5, fill=RED)
    for h in (0, 6, 12, 18, 23):
        d.text((x0 + h * slot + slot / 2, gy + 272), f"{h:02d}", font=font("Medium", 24), fill=DIM, anchor="mm")
    # слова
    if chips:
        wy = 1026
        d.text((P, wy), "Любимые слова", font=font("Bold", 32), fill=WHITE, anchor="lm")
        for x, y, tw, w, c in chips:
            top_ = wy + 36 + y
            d.rounded_rectangle([x, top_, x + tw, top_ + 54], radius=27, fill=(22, 25, 36))
            d.text((x + 26, top_ + 27), w, font=f_chip, fill=(232, 236, 244), anchor="lm")
            d.text((x + 26 + probe.textlength(w, font=f_chip) + 12, top_ + 29), str(c), font=f_cnt, fill=DIM, anchor="lm")
    fy = H - 60
    d.text((P, fy), "Без медиа" if not st["media"] else f"Медиа: {st['media']}", font=font("Medium", 28), fill=DIM, anchor="lm")
    d.text((W - P, fy), "Clerk · @clerkdesk_bot", font=font("Medium", 28), fill=DIM, anchor="rm")
    return im


@cmd("stat")
async def c_stat(m, owner, raw, name):
    from datetime import datetime
    bc, chat = m.business_connection_id, m.chat.id
    await ctx.rm(bc, m.message_id)
    since = int(time.time()) - 7 * 86400
    rows = await ctx.q("SELECT ts, uid, text, ctype FROM msgs WHERE conn=? AND chat=? AND ts>=? "
                       "AND (text IS NULL OR (text NOT LIKE '.%' AND text NOT LIKE '/%')) ORDER BY ts",
                       (bc, chat, since))
    if not rows:
        return await ctx.note(owner, "За 7 дней в этом чате нет сохранённых сообщений")
    peer = peer_name(m)
    st = calc_stats([tuple(r) for r in rows], owner, ctx.TZ, datetime.now(ctx.TZ), peer)
    out = await asyncio.to_thread(lambda: to_png(make_stat_card(st)))
    await ctx.bot.send_photo(owner, BufferedInputFile(out, "stat.png"))


# ======================================================================
# медиа: .save .vnote .vreverse .msay .fsay
# ======================================================================

@cmd("save")
async def c_save(m, owner, raw, name):
    rp = m.reply_to_message
    if not rp:
        return await ctx.note(owner, "Ответь командой .save на сообщение, которое нужно сохранить")
    who = esc(rp.from_user.full_name if rp.from_user else chat_name(m))
    head = f"💾 <b>Сохранено</b> · чат с {esc(chat_name(m))} · от {who}"
    cap = (rp.caption or "")
    full = head + (f"\n\n{esc(cap)}" if cap else "")
    kinds = [("photo", rp.photo[-1].file_id if rp.photo else None), ("video", rp.video and rp.video.file_id),
             ("voice", rp.voice and rp.voice.file_id), ("video_note", rp.video_note and rp.video_note.file_id),
             ("audio", rp.audio and rp.audio.file_id), ("animation", rp.animation and rp.animation.file_id),
             ("sticker", rp.sticker and rp.sticker.file_id), ("document", rp.document and rp.document.file_id)]
    sent = False
    if rp.text:
        await ctx.bot.send_message(owner, f"{head}\n\n{esc(rp.text)}"[:4000], parse_mode="HTML")
        sent = True
    else:
        for kind, fid in kinds:
            if fid:
                await ctx.resend(owner, kind, fid, caption=full[:1024], parse_mode="HTML")
                sent = True
                break
    if not sent:
        return await ctx.note(owner, ".save: этот тип сообщения сохранить нельзя")
    await ctx.rm(m.business_connection_id, m.message_id)


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


async def run_ff(args, timeout=150):
    exe = ffmpeg_exe()
    if not exe:
        raise RuntimeError("ffmpeg недоступен: проверь, что в requirements.txt есть imageio-ffmpeg")
    p = await asyncio.create_subprocess_exec(exe, "-y", "-loglevel", "error", *args,
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        _, err = await asyncio.wait_for(p.communicate(), timeout)
    except asyncio.TimeoutError:
        p.kill()
        raise RuntimeError("обработка заняла слишком много времени")
    if p.returncode:
        raise RuntimeError("ffmpeg: " + err.decode(errors="ignore")[-200:])


MAX_DL = 20 * 1024 * 1024  # лимит скачивания для ботов


async def download_media(rp, kinds):
    for k in kinds:
        obj = getattr(rp, k, None)
        if obj:
            if getattr(obj, "file_size", 0) and obj.file_size > MAX_DL:
                raise RuntimeError("файл больше 20 МБ — Telegram не отдаёт такие файлы ботам")
            buf = await ctx.bot.download(obj.file_id)
            return k, buf.getvalue()
    return None, None


@cmd("vnote")
async def c_vnote(m, owner, raw, name):
    rp = m.reply_to_message
    if not rp:
        return await ctx.note(owner, "Ответь командой .vnote на видео")
    kind, data = await download_media(rp, ("video", "animation"))
    if not data:
        return await ctx.note(owner, "Ответь командой .vnote на видео или GIF")
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "in.mp4", Path(td) / "out.mp4"
        src.write_bytes(data)
        await ctx.bot.send_chat_action(m.chat.id, "record_video_note", business_connection_id=m.business_connection_id)
        await run_ff(["-i", str(src), "-t", "59", "-vf", "crop='min(iw,ih)':'min(iw,ih)',scale=384:384",
                      "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
                      "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(dst)])
        out = dst.read_bytes()
    await ctx.rm(m.business_connection_id, m.message_id)
    await ctx.bot.send_video_note(m.chat.id, BufferedInputFile(out, "note.mp4"), length=384,
                                  business_connection_id=m.business_connection_id)


@cmd("vreverse")
async def c_vreverse(m, owner, raw, name):
    rp = m.reply_to_message
    if not rp:
        return await ctx.note(owner, "Ответь командой .vreverse на видео, кружок, GIF или голосовое")
    kind, data = await download_media(rp, ("voice", "audio", "video", "video_note", "animation"))
    if not data:
        return await ctx.note(owner, "Ответь командой .vreverse на видео, кружок, GIF или голосовое")
    bc, chat = m.business_connection_id, m.chat.id
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.bin"
        src.write_bytes(data)
        if kind in ("voice", "audio"):
            dst = Path(td) / "out.ogg"
            await run_ff(["-t", "120", "-i", str(src), "-af", "areverse", "-c:a", "libopus", "-b:a", "48k", str(dst)])
            out = dst.read_bytes()
            await ctx.rm(bc, m.message_id)
            return await ctx.bot.send_voice(chat, BufferedInputFile(out, "rev.ogg"), business_connection_id=bc)
        dst = Path(td) / "out.mp4"
        await run_ff(["-t", "20", "-i", str(src), "-vf", "scale='min(480,iw)':-2,reverse", "-af", "areverse",
                      "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p",
                      "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(dst)], timeout=180)
        out = dst.read_bytes()
    await ctx.rm(bc, m.message_id)
    f = BufferedInputFile(out, "rev.mp4")
    if kind == "video_note":
        await ctx.bot.send_video_note(chat, f, business_connection_id=bc)
    elif kind == "animation":
        await ctx.bot.send_animation(chat, f, business_connection_id=bc)
    else:
        await ctx.bot.send_video(chat, f, supports_streaming=True, business_connection_id=bc)


VOICES = {("m", "ru"): "ru-RU-DmitryNeural", ("f", "ru"): "ru-RU-SvetlanaNeural",
          ("m", "en"): "en-US-GuyNeural", ("f", "en"): "en-US-JennyNeural"}


@cmd("msay", "fsay")
async def c_say(m, owner, raw, name):
    rp = m.reply_to_message
    text = (raw or (rp and (rp.text or rp.caption)) or "").strip()
    if not text:
        return await ctx.note(owner, f"Формат: .{name} текст (или ответом на сообщение с текстом)")
    text = text[:600]
    cyr = len(re.findall("[а-яА-ЯёЁ]", text))
    lat = len(re.findall("[a-zA-Z]", text))
    lang = "en" if lat > cyr else "ru"
    voice = VOICES[("m" if name == "msay" else "f", lang)]
    try:
        import edge_tts
    except ImportError:
        raise RuntimeError("не установлен edge-tts: проверь requirements.txt")
    bc, chat = m.business_connection_id, m.chat.id
    await ctx.bot.send_chat_action(chat, "record_voice", business_connection_id=bc)
    with tempfile.TemporaryDirectory() as td:
        mp3, ogg = Path(td) / "s.mp3", Path(td) / "s.ogg"
        try:
            await asyncio.wait_for(edge_tts.Communicate(text, voice).save(str(mp3)), 60)
        except Exception as e:
            raise RuntimeError(f"сервис озвучки недоступен ({type(e).__name__})")
        try:
            await run_ff(["-i", str(mp3), "-c:a", "libopus", "-b:a", "40k", "-ar", "48000", "-ac", "1", str(ogg)])
            data, fname = ogg.read_bytes(), "say.ogg"
        except RuntimeError:
            data, fname = mp3.read_bytes(), "say.mp3"
    await ctx.rm(bc, m.message_id)
    await ctx.bot.send_voice(chat, BufferedInputFile(data, fname), business_connection_id=bc)


# ======================================================================
# игры
# ======================================================================

GAMES = {}


def new_game(kind, m, owner, **extra):
    now = time.time()
    for k in [k for k, v in GAMES.items() if now - v["t"] > 6 * 3600]:
        GAMES.pop(k, None)
    gid = secrets.token_hex(3)
    opp = m.chat.id
    g = dict(kind=kind, gid=gid, owner=owner, opp=opp, bc=m.business_connection_id, chat=m.chat.id,
             mid=m.message_id, t=now, lock=asyncio.Lock(),
             names={owner: (m.from_user.first_name if m.from_user else "Я"), opp: chat_name(m)})
    g.update(extra)
    GAMES[gid] = g
    return g


async def g_edit(g, text, kb=None):
    try:
        await ctx.bot.edit_message_text(text, business_connection_id=g["bc"], chat_id=g["chat"],
                                        message_id=g["mid"], parse_mode="HTML", reply_markup=kb)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            raise


def other(g, uid):
    return g["opp"] if uid == g["owner"] else g["owner"]


@router.callback_query(F.data.startswith("g:"))
async def g_cb(c: CallbackQuery):
    parts = c.data.split(":", 3)
    if len(parts) < 4:
        return await c.answer()
    _, kind, gid, arg = parts
    g = GAMES.get(gid)
    if not g:
        return await c.answer("Игра устарела — запусти новую командой", show_alert=True)
    if c.from_user.id not in (g["owner"], g["opp"]):
        return await c.answer("Это чужая игра")
    h = HANDLERS.get(kind)
    if not h:
        return await c.answer()
    try:
        async with g["lock"]:
            await h(c, g, arg)
    except Exception:
        logging.exception("game %s failed", kind)
        await c.answer("Ошибка игры")


# ---------- крестики-нолики ----------
LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]


def ttt_winner(b):
    for a, x, y in LINES:
        if b[a] and b[a] == b[x] == b[y]:
            return b[a]
    return "draw" if all(b) else None


def ttt_view(g):
    b, o, p = g["board"], esc(g["names"][g["owner"]]), esc(g["names"][g["opp"]])
    w = ttt_winner(b)
    head = f"❌ <b>{o}</b>  vs  ⭕ <b>{p}</b>"
    if w == "X":
        status = f"🏆 Победил ❌ <b>{o}</b>"
    elif w == "O":
        status = f"🏆 Победил ⭕ <b>{p}</b>"
    elif w == "draw":
        status = "🤝 Ничья"
    else:
        status = "Ход: " + (f"❌ {o}" if g["turn"] == "X" else f"⭕ {p}")
    sym = {"": "▫️", "X": "❌", "O": "⭕"}
    rows = [[_ib(sym[b[r * 3 + k]], f"g:ttt:{g['gid']}:{r * 3 + k}") for k in range(3)] for r in range(3)]
    if w:
        rows = [[_ib(sym[b[r * 3 + k]], f"g:ttt:{g['gid']}:x") for k in range(3)] for r in range(3)]
        rows.append([_ib("🔁 Реванш", f"g:ttt:{g['gid']}:re")])
    return f"{head}\n\n{status}", _kb(rows)


async def ttt_cb(c, g, arg):
    uid = c.from_user.id
    if arg == "re":
        g["board"], g["turn"] = [""] * 9, "X"
        g["owner"], g["opp"] = g["opp"], g["owner"]  # меняются сторонами
        await g_edit(g, *ttt_view(g))
        return await c.answer("Новая партия")
    if arg == "x" or ttt_winner(g["board"]):
        return await c.answer()
    mine = "X" if uid == g["owner"] else "O"
    if mine != g["turn"]:
        return await c.answer("Сейчас ход соперника")
    i = int(arg)
    if g["board"][i]:
        return await c.answer("Клетка занята")
    g["board"][i] = mine
    g["turn"] = "O" if mine == "X" else "X"
    await g_edit(g, *ttt_view(g))
    await c.answer()


@cmd("ttt")
async def c_ttt(m, owner, raw, name):
    g = new_game("ttt", m, owner, board=[""] * 9, turn="X")
    text, kb = ttt_view(g)
    await ctx.edit_own(m, text, parse_mode="HTML", reply_markup=kb)


# ---------- камень-ножницы-бумага ----------
RPS = {"r": "🪨 Камень", "s": "✂️ Ножницы", "p": "📄 Бумага"}
BEATS = {"r": "s", "s": "p", "p": "r"}


def rps_view(g, last=None):
    o, p = esc(g["names"][g["owner"]]), esc(g["names"][g["opp"]])
    sc = g["score"]
    lines = [f"🪨✂️📄 <b>Камень, ножницы, бумага</b>", f"<b>{o}</b> {sc[g['owner']]} : {sc[g['opp']]} <b>{p}</b>", ""]
    if last:
        lines += [last, ""]
    ch = g["choice"]
    lines.append(f"{o}: {'✅ выбрал' if g['owner'] in ch else '⏳ думает'}")
    lines.append(f"{p}: {'✅ выбрал' if g['opp'] in ch else '⏳ думает'}")
    kb = _kb([[_ib(v, f"g:rps:{g['gid']}:{k}") for k, v in RPS.items()]])
    return "\n".join(lines), kb


async def rps_cb(c, g, arg):
    uid = c.from_user.id
    if uid in g["choice"]:
        return await c.answer("Ты уже выбрал, ждём соперника")
    g["choice"][uid] = arg
    if len(g["choice"]) < 2:
        await g_edit(g, *rps_view(g))
        return await c.answer(f"Ты выбрал: {RPS[arg]}")
    a, b = g["choice"][g["owner"]], g["choice"][g["opp"]]
    o, p = esc(g["names"][g["owner"]]), esc(g["names"][g["opp"]])
    if a == b:
        res = "🤝 Ничья"
    elif BEATS[a] == b:
        g["score"][g["owner"]] += 1
        res = f"🏆 Раунд за <b>{o}</b>"
    else:
        g["score"][g["opp"]] += 1
        res = f"🏆 Раунд за <b>{p}</b>"
    last = f"{o}: {RPS[a]}\n{p}: {RPS[b]}\n{res}"
    g["choice"] = {}
    await g_edit(g, *rps_view(g, last))
    await c.answer()


@cmd("rps")
async def c_rps(m, owner, raw, name):
    g = new_game("rps", m, owner, choice={}, score={owner: 0, m.chat.id: 0})
    text, kb = rps_view(g)
    await ctx.edit_own(m, text, parse_mode="HTML", reply_markup=kb)


# ---------- дуэль на реакцию ----------
def duel_view(g, text):
    done = g["phase"] == "done"
    label = "🔁 Реванш" if done else "🔫 Огонь!"
    return f"⚔️ <b>Дуэль</b>\n\n{text}", _kb([[_ib(label, f"g:duel:{g['gid']}:{'re' if done else 'fire'}")]])


async def duel_arm(g):
    await asyncio.sleep(random.uniform(2.5, 6.5))
    async with g["lock"]:
        if g["phase"] != "wait":
            return
        g["phase"], g["t0"] = "go", time.monotonic()
        await g_edit(g, *duel_view(g, "🔥 <b>ОГОНЬ!</b> Жми!"))


async def duel_cb(c, g, arg):
    uid = c.from_user.id
    names = g["names"]
    if arg == "re":
        g["phase"] = "wait"
        await g_edit(g, *duel_view(g, "Жди сигнала… <i>не жми раньше времени!</i>"))
        ctx.spawn(duel_arm(g))
        return await c.answer("Реванш!")
    if g["phase"] == "done":
        return await c.answer()
    if g["phase"] == "wait":
        g["phase"] = "done"
        await g_edit(g, *duel_view(g, f"💥 <b>{esc(names[uid])}</b> выстрелил раньше сигнала — фальстарт!\n"
                                      f"🏆 Побеждает <b>{esc(names[other(g, uid)])}</b>"))
        return await c.answer("Фальстарт!")
    ms = (time.monotonic() - g["t0"]) * 1000
    g["phase"] = "done"
    await g_edit(g, *duel_view(g, f"🏆 <b>{esc(names[uid])}</b> выстрелил первым\n<i>реакция ≈ {ms:.0f} мс</i>"))
    await c.answer("Попал!")


@cmd("duel")
async def c_duel(m, owner, raw, name):
    g = new_game("duel", m, owner, phase="wait", t0=0.0)
    text, kb = duel_view(g, "Жди сигнала… <i>не жми раньше времени!</i>")
    await ctx.edit_own(m, text, parse_mode="HTML", reply_markup=kb)
    ctx.spawn(duel_arm(g))


# ---------- виселица ----------
WORDS = [("ЧЕРЕПАХА", "животное"), ("КРОКОДИЛ", "животное"), ("ПИНГВИН", "животное"), ("ЖИРАФ", "животное"),
         ("ХОМЯК", "животное"), ("ОСЬМИНОГ", "животное"), ("БАБОЧКА", "насекомое"), ("СТРЕКОЗА", "насекомое"),
         ("ХОЛОДИЛЬНИК", "бытовая техника"), ("ПЫЛЕСОС", "бытовая техника"), ("МИКРОВОЛНОВКА", "бытовая техника"),
         ("ТЕЛЕФОН", "гаджет"), ("НАУШНИКИ", "гаджет"), ("КЛАВИАТУРА", "компьютер"), ("МОНИТОР", "компьютер"),
         ("ПРОГРАММИСТ", "профессия"), ("ПОЖАРНЫЙ", "профессия"), ("АСТРОНАВТ", "профессия"), ("ВРАЧ", "профессия"),
         ("БАНАН", "фрукт"), ("АПЕЛЬСИН", "фрукт"), ("АРБУЗ", "ягода"), ("КЛУБНИКА", "ягода"),
         ("ШОКОЛАД", "сладость"), ("МОРОЖЕНОЕ", "сладость"), ("ПЕЛЬМЕНИ", "еда"), ("БУТЕРБРОД", "еда"),
         ("ПИЦЦА", "еда"), ("ШАУРМА", "еда"), ("ВЕЛОСИПЕД", "транспорт"), ("САМОЛЁТ".replace("Ё", "Е"), "транспорт"),
         ("ТРАМВАЙ", "транспорт"), ("ВЕРТОЛЕТ", "транспорт"), ("ГИТАРА", "музыка"), ("ПИАНИНО", "музыка"),
         ("БАРАБАН", "музыка"), ("ФУТБОЛ", "спорт"), ("БАСКЕТБОЛ", "спорт"), ("ХОККЕЙ", "спорт"),
         ("ПЛАНЕТА", "космос"), ("ГАЛАКТИКА", "космос"), ("ТЕЛЕСКОП", "космос"), ("ВУЛКАН", "природа"),
         ("ВОДОПАД", "природа"), ("РАДУГА", "природа"), ("МАТРЕШКА", "сувенир"), ("БАЛАЛАЙКА", "музыка")]
ALPHA = "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
STAGES = [
    "  +---+\n  |   |\n      |\n      |\n      |\n      |\n=========",
    "  +---+\n  |   |\n  O   |\n      |\n      |\n      |\n=========",
    "  +---+\n  |   |\n  O   |\n  |   |\n      |\n      |\n=========",
    "  +---+\n  |   |\n  O   |\n /|   |\n      |\n      |\n=========",
    "  +---+\n  |   |\n  O   |\n /|\\  |\n      |\n      |\n=========",
    "  +---+\n  |   |\n  O   |\n /|\\  |\n /    |\n      |\n=========",
    "  +---+\n  |   |\n  O   |\n /|\\  |\n / \\  |\n      |\n=========",
]


def hm_view(g):
    w, used = g["word"], g["used"]
    wrong = [x for x in used if x not in w]
    shown = " ".join(ch if ch in used or g["over"] else "_" for ch in w)
    won = all(ch in used for ch in w)
    lost = len(wrong) >= 6
    g["over"] = won or lost
    shown = " ".join(ch if ch in used or g["over"] else "_" for ch in w)
    status = "🏆 <b>Слово угадано!</b>" if won else f"💀 <b>Проигрыш.</b> Слово: <b>{w}</b>" if lost else \
        "Угадывайте по одной букве"
    text = (f"🔤 <b>Виселица</b> · <i>{esc(g['hint'])}</i>\n\n<pre>{STAGES[min(len(wrong), 6)]}</pre>\n"
            f"<code>{shown}</code>\n\nОшибки: {len(wrong)}/6 {' '.join(wrong)}\n\n{status}")
    if g["over"]:
        return text, _kb([[_ib("🔁 Новое слово", f"g:hm:{g['gid']}:re")]])
    rows = []
    for r in range(0, len(ALPHA), 8):
        rows.append([_ib("·" if ch in used else ch, f"g:hm:{g['gid']}:{ch}") for ch in ALPHA[r:r + 8]])
    return text, _kb(rows)


async def hm_cb(c, g, arg):
    if arg == "re":
        g["word"], g["hint"] = random.choice(WORDS)
        g["used"], g["over"] = [], False
        await g_edit(g, *hm_view(g))
        return await c.answer("Новое слово")
    if g["over"] or arg in g["used"]:
        return await c.answer()
    g["used"].append(arg)
    await g_edit(g, *hm_view(g))
    await c.answer("Есть такая!" if arg in g["word"] else "Нет такой буквы")


@cmd("hangman")
async def c_hangman(m, owner, raw, name):
    w, hint = random.choice(WORDS)
    g = new_game("hm", m, owner, word=w, hint=hint, used=[], over=False)
    text, kb = hm_view(g)
    await ctx.edit_own(m, text, parse_mode="HTML", reply_markup=kb)


# ---------- серия: больше или меньше ----------
def st_view(g, note_=""):
    if g["over"]:
        return (f"📈 <b>Серия</b>\n\n💥 {note_}\nСерия: <b>{g['streak']}</b>\n🏆 Рекорд чата: <b>{g['best']}</b>",
                _kb([[_ib("🔁 Заново", f"g:st:{g['gid']}:re")]]))
    return (f"📈 <b>Серия</b>\n\nЧисло: <b>{g['cur']}</b> (от 1 до 100)\nСледующее будет больше или меньше?\n\n"
            f"Серия: <b>{g['streak']}</b> · 🏆 Рекорд чата: <b>{g['best']}</b>" + (f"\n{note_}" if note_ else ""),
            _kb([[_ib("⬆️ Больше", f"g:st:{g['gid']}:hi"), _ib("⬇️ Меньше", f"g:st:{g['gid']}:lo")]]))


async def st_cb(c, g, arg):
    if arg == "re":
        g.update(cur=random.randint(2, 99), streak=0, over=False)
        await g_edit(g, *st_view(g))
        return await c.answer("Заново")
    if g["over"]:
        return await c.answer()
    new = random.randint(1, 100)
    while new == g["cur"]:
        new = random.randint(1, 100)
    ok = (new > g["cur"]) == (arg == "hi")
    old = g["cur"]
    if ok:
        g["streak"] += 1
        g["cur"] = new
        if g["streak"] > g["best"]:
            g["best"] = g["streak"]
            await ctx.q("INSERT INTO records VALUES(?,?,?,?) ON CONFLICT(scope,game,uid) DO UPDATE SET best=EXCLUDED.best",
                        (g["chat"], "streak", 0, g["best"]))
        await g_edit(g, *st_view(g, f"✅ Было {old}, стало <b>{new}</b>"))
        return await c.answer("Верно!")
    g["over"] = True
    await g_edit(g, *st_view(g, f"Было {old}, выпало <b>{new}</b>"))
    await c.answer("Мимо")


@cmd("streak")
async def c_streak(m, owner, raw, name):
    r = await ctx.q("SELECT best FROM records WHERE scope=? AND game='streak' AND uid=0", (m.chat.id,), one=True)
    g = new_game("st", m, owner, cur=random.randint(2, 99), streak=0, best=r[0] if r else 0, over=False)
    text, kb = st_view(g)
    await ctx.edit_own(m, text, parse_mode="HTML", reply_markup=kb)


# ---------- викторина ----------
QUIZ = {
    "география": [
        ("Столица Австралии?", ["Канберра", "Сидней", "Мельбурн", "Брисбен"], 0, "Сидней крупнее, но столица — Канберра."),
        ("Какая река самая длинная в Европе?", ["Волга", "Дунай", "Днепр", "Рейн"], 0, ""),
        ("Какой океан самый большой?", ["Тихий", "Атлантический", "Индийский", "Северный Ледовитый"], 0, ""),
        ("Самое глубокое озеро в мире?", ["Байкал", "Виктория", "Ладожское", "Верхнее"], 0, "Максимальная глубина Байкала — около 1642 м."),
        ("Столица Канады?", ["Оттава", "Торонто", "Монреаль", "Ванкувер"], 0, ""),
        ("В какой стране находится Мачу-Пикчу?", ["Перу", "Мексика", "Чили", "Боливия"], 0, ""),
        ("Какая пустыня самая большая жаркая пустыня мира?", ["Сахара", "Гоби", "Калахари", "Атакама"], 0, ""),
        ("Какая страна самая большая по площади?", ["Россия", "Канада", "Китай", "США"], 0, ""),
        ("Самая высокая гора мира над уровнем моря?", ["Эверест", "К2", "Эльбрус", "Килиманджаро"], 0, ""),
        ("Столица Турции?", ["Анкара", "Стамбул", "Измир", "Анталья"], 0, ""),
        ("Какой пролив отделяет Европу от Африки?", ["Гибралтарский", "Босфор", "Ла-Манш", "Берингов"], 0, ""),
        ("В какой стране находится Колизей?", ["Италия", "Греция", "Испания", "Франция"], 0, ""),
    ],
    "наука": [
        ("Химический символ золота?", ["Au", "Ag", "Fe", "Gd"], 0, "Au — от латинского aurum."),
        ("Сколько планет в Солнечной системе?", ["8", "7", "9", "10"], 0, ""),
        ("Какую планету называют «красной»?", ["Марс", "Венера", "Юпитер", "Меркурий"], 0, ""),
        ("Самый твёрдый природный материал?", ["Алмаз", "Кварц", "Гранит", "Сталь"], 0, ""),
        ("Каким газом мы дышим, чтобы жить?", ["Кислород", "Азот", "Углекислый газ", "Гелий"], 0, ""),
        ("Сколько костей у взрослого человека?", ["206", "180", "250", "300"], 0, ""),
        ("Какова химическая формула воды?", ["H2O", "CO2", "O2", "NaCl"], 0, ""),
        ("Самая большая планета Солнечной системы?", ["Юпитер", "Сатурн", "Нептун", "Земля"], 0, ""),
        ("Ближайшая к Солнцу планета?", ["Меркурий", "Венера", "Марс", "Земля"], 0, ""),
        ("Какая частица имеет отрицательный заряд?", ["Электрон", "Протон", "Нейтрон", "Фотон"], 0, ""),
        ("Что изучает ботаника?", ["Растения", "Животных", "Камни", "Звёзды"], 0, ""),
        ("Приблизительная скорость света?", ["300 000 км/с", "30 000 км/с", "3 000 км/с", "3 000 000 км/с"], 0, ""),
    ],
    "история": [
        ("В каком году началась Вторая мировая война?", ["1939", "1914", "1941", "1945"], 0, ""),
        ("Кто первым полетел в космос?", ["Юрий Гагарин", "Герман Титов", "Нил Армстронг", "Алексей Леонов"], 0, "12 апреля 1961 года."),
        ("В каком году человек впервые высадился на Луну?", ["1969", "1961", "1975", "1957"], 0, ""),
        ("В каком году распался СССР?", ["1991", "1989", "1993", "1985"], 0, ""),
        ("Кто написал роман «Война и мир»?", ["Лев Толстой", "Фёдор Достоевский", "Антон Чехов", "Иван Тургенев"], 0, ""),
        ("Какой город был столицей Российской империи до 1918 года?", ["Санкт-Петербург", "Москва", "Киев", "Казань"], 0, ""),
        ("Кто получил патент на телефон в 1876 году?", ["Александр Белл", "Томас Эдисон", "Никола Тесла", "Сэмюэл Морзе"], 0, ""),
        ("В каком году пала Берлинская стена?", ["1989", "1991", "1985", "1979"], 0, ""),
        ("Кто стал первой женщиной в космосе?", ["Валентина Терешкова", "Светлана Савицкая", "Салли Райд", "Елена Кондакова"], 0, ""),
        ("Кто в 1492 году достиг берегов Америки на кораблях под испанским флагом?", ["Христофор Колумб", "Васко да Гама", "Фернан Магеллан", "Джеймс Кук"], 0, ""),
    ],
    "разное": [
        ("Сколько цветов в радуге?", ["7", "6", "8", "5"], 0, ""),
        ("Сколько игроков одной команды одновременно на поле в футболе?", ["11", "10", "9", "12"], 0, ""),
        ("Какое животное быстрее всех бегает на суше?", ["Гепард", "Лев", "Антилопа", "Лошадь"], 0, ""),
        ("Сколько струн у классической гитары?", ["6", "4", "5", "7"], 0, ""),
        ("Какой язык программирования назван в честь британской комик-группы?", ["Python", "Java", "Ruby", "Swift"], 0, "Monty Python."),
        ("Кто вместе с Полом Алленом основал Microsoft?", ["Билл Гейтс", "Стив Джобс", "Марк Цукерберг", "Илон Маск"], 0, ""),
        ("Сколько клеток на шахматной доске?", ["64", "36", "100", "49"], 0, ""),
        ("Самое большое животное на Земле?", ["Синий кит", "Слон", "Белая акула", "Жираф"], 0, ""),
        ("Как зовут главного героя фильма «Матрица»?", ["Нео", "Морфеус", "Тринити", "Смит"], 0, ""),
        ("Сколько минут длится основное время футбольного матча?", ["90", "60", "80", "100"], 0, ""),
        ("Какая птица самая маленькая в мире?", ["Колибри", "Воробей", "Синица", "Ласточка"], 0, ""),
        ("Родина пиццы?", ["Италия", "Франция", "США", "Греция"], 0, ""),
    ],
}


@cmd("quiz")
async def c_quiz(m, owner, raw, name):
    cat = raw.lower().strip()
    if cat and cat not in QUIZ:
        return await ctx.note(owner, "Темы .quiz: " + ", ".join(QUIZ) + " (или без темы — случайно)")
    pool = QUIZ[cat] if cat else [x for v in QUIZ.values() for x in v]
    qn, opts, right, why = random.choice(pool)
    order = list(range(len(opts)))
    random.shuffle(order)
    options = [opts[i] for i in order]
    correct = order.index(right)
    await ctx.rm(m.business_connection_id, m.message_id)
    kw = {"explanation": why} if why else {}
    await ctx.bot.send_poll(m.chat.id, "🧠 " + qn, options, type="quiz", correct_option_id=correct,
                            is_anonymous=False, business_connection_id=m.business_connection_id, **kw)


HANDLERS = {"ttt": ttt_cb, "rps": rps_cb, "duel": duel_cb, "hm": hm_cb, "st": st_cb}
