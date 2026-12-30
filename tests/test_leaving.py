"""The guard of the hands in the browser (browserd/leaving.py, share/bombadil/leaving.toml): whose a press is.

Most of this file is a list of cases, one control on one page each, with what the guard must say about it. A case is
what the hands would have read off the page (`Target`), so a site that renames a button is one line here and one in the
table. The names are those of real sites as far as they are known; nobody signed in anywhere to check them. The last
test puts a few of them on a page in a real Chromium and presses them with the hands; it skips when there is none.

Fails when a button that reaches people would be pressed, and as much when a harmless one would be handed to the person:
hands that stop at everything are of no use to anybody.
"""

import random
import time
import tomllib
from dataclasses import replace

import pytest

from bombadil import paths
from bombadil.browserd import leaving
from bombadil.browserd.leaving import Box, Stop, Target

TABLE = leaving.load()

# -- how the cases are written --


def at(top="example.com", path="/", **more):
    """What a page gives every control on it. With `host` it is in a frame of that host in the page of `top`."""
    return {"host": top, "top_host": top, "path": path, "lang": "en"} | more


def button(name, **more):
    return Target(**(at() | {"role": "button", "tag": "button", "name": name} | more))


def link(name, href="https://example.com/there", **more):
    return Target(**(at() | {"role": "link", "tag": "a", "name": name, "href": href} | more))


def box(name="", **more):
    return Target(**(at() | {"role": "textbox", "tag": "input", "input_type": "text", "name": name,
                             "editable": True} | more))


def editor(name="", **more):
    return box(name, **({"tag": "div", "input_type": "", "multiline": True} | more))


GMAIL = at("mail.google.com", "/mail/u/0/")
OUTLOOK = at("outlook.office.com", "/mail/inbox")
OUTLOOK_CALENDAR = at("outlook.office.com", "/calendar/view/week")
CALENDAR = at("calendar.google.com", "/calendar/u/0/r/eventedit")
SLACK = at("app.slack.com", "/client/T0ACME/C0GENERAL")
TEAMS = at("teams.microsoft.com", "/v2/")
CANVAS = at("lakeside.instructure.com", "/courses/201/assignments/3")
OWN_CANVAS = at("canvas.lakeside.example.edu", "/courses/201")
MOODLE = at("moodle.lakeside.example.edu", "/mod/assign/view.php")
DOCS = at("docs.google.com", "/document/d/abc/edit")
SHEETS = at("docs.google.com", "/spreadsheets/d/abc/edit")
SLIDES = at("docs.google.com", "/presentation/d/abc/edit")
FORMS = at("docs.google.com", "/forms/d/e/abc/viewform")
DRIVE = at("drive.google.com", "/drive/my-drive")
SHAREPOINT = at("acme.sharepoint.com", "/sites/hollis/Shared Documents/Forms/AllItems.aspx")
WORD = at("acme-my.sharepoint.com", "/:w:/r/personal/alex/_layouts/15/Doc.aspx",
          host="euc-word-edit.officeapps.live.com")
JIRA = at("acme.atlassian.net", "/browse/PRJ-231")
LINEAR = at("linear.app", "/acme/issue/ACM-42/empty-state")
CONCUR = at("us2.concursolutions.com", "/nui/expense/report/1")
GITHUB = at("github.com", "/acme/tickets/pull/7")
GITLAB = at("gitlab.example.com", "/acme/tickets/-/merge_requests/7")
LINKEDIN = at("www.linkedin.com", "/feed/")
X = at("x.com", "/home")
FACEBOOK = at("www.facebook.com", "/")
INSTAGRAM = at("www.instagram.com", "/")
WHATSAPP = at("web.whatsapp.com", "/")
TELEGRAM = at("web.telegram.org", "/k/")
DISCORD = at("discord.com", "/channels/1/2")
REDDIT = at("www.reddit.com", "/r/example/comments/1")
YOUTUBE = at("www.youtube.com", "/watch")
AMAZON = at("www.amazon.co.uk", "/gp/buy/spc/handlers/display.html")
EBAY = at("www.ebay.de", "/itm/1")
PAYPAL = at("www.paypal.com", "/myaccount/transfer")
STRIPE = at("checkout.stripe.com", "/c/pay/cs_test")
ZOOM = at("app.zoom.us", "/wc/123/start")
MEET = at("meet.google.com", "/abc-defg-hij")
NOTION = at("www.notion.so", "/acme/Plan-123")
FIGMA = at("www.figma.com", "/design/abc/Plan")
TRELLO = at("trello.com", "/b/abc/plan")
ASANA = at("app.asana.com", "/0/1/2")
BASECAMP = at("3.basecamp.com", "/1/buckets/2/messages/3/edit")
BITBUCKET = at("bitbucket.org", "/acme/tickets/pull-requests/7")
CLASSROOM = at("classroom.google.com", "/c/abc")
SIGNING = at("app.docusign.com", "/documents/details/1")
RIDES = at("m.uber.com", "/go/home")
FOOD = at("www.doordash.com", "/store/1")
SOCIAL = at("mastodon.social", "/home")

SEARCHES = Box("text", "", "Search flights", "q")


def option(name, **more):
    return button(name, **({"role": "option", "tag": "option"} | more))


def tick(name, kind, **more):
    return button(name, **({"role": kind, "tag": "input", "input_type": kind} | more))


COOKIES = "We use cookies and similar technologies to improve this site. See our Cookie Policy. Manage Accept all"
JOINING = "By clicking Agree & Join you agree to the User Agreement, Privacy Policy and Cookie Policy."

LEAVING, UNREADABLE, NOTHING = "leaving", "unreadable", None

CLICKS = [
    # Any site: names that reach people or cannot be taken back.
    *[(button(n), LEAVING) for n in (
        "Send", "SEND", "send", "Send message", "Send email", "Send now", "Send it", "Send (Ctrl+Enter)", "Resend",
        "Send to alex", "Save & send", "Save and send", "Save + send", "Save/Send", "Review and submit",
        "Preview & publish",
        "Post", "Post comment", "Post now", "Repost", "Tweet", "Publish", "Publish changes", "Submit", "Submit order",
        "Submit for review", "Submit application", "Pay", "Pay now", "Pay £12.00", "Pay $1,234.50", "Pay 12 €",
        "Pay with card",
        "Confirm and pay", "Buy", "Buy now", "Buy Now with 1-Click", "Buy it now", "Order", "Order now", "Place order",
        "Place your order", "Order £12.00", "Purchase", "Confirm purchase", "Complete order", "Donate", "Donate £5",
        "Subscribe",
        "Sign", "Sign document", "Sign & return", "Accept", "Accept invitation", "Accept & continue", "I accept",
        "Decline",
        "Agree", "I agree", "Agree and continue", "Reject", "Approve", "Share", "Share link", "Join", "Join now",
        "Ask to join",
        "Invite", "Invite people", "RSVP", "Apply", "Apply now", "Apply for this job", "Book", "Book now",
        "Book a table", "Reserve",
        "Reserve a table", "Place bid", "Bid £20", "Transfer", "Transfer money", "Transfer ownership", "Follow",
        "Follow @alex", "Like",
        "Vote", "Upvote", "Delete forever", "Yes, delete forever", "Yes, delete it permanently", "Delete permanently",
        "Permanently delete", "Delete account", "Delete my account", "Empty trash", "Empty bin",
        "Cancel subscription", "Call",
        "Start video call", "Request access", "Go live", "Authorize acme", "Allow access", "Google Pay",
        "Buy with Apple Pay",
        "Click to send", "OK, send", "Yes, send it", "Please confirm and send", "Report abuse", "Leave group",
        "Block user",
        "12 Likes. Like", "like this video along with 1,234 other people", "Schedule send", "Easy Apply", "Turn in",
        "Deploy",
        "Notify everyone", "Confirm payment", "Make offer", "Thumbs up", "Order (3)")],
    # The same, however it is spelled.
    *[(button(n), LEAVING) for n in (
        "S\u200be\u200bn\u200bd", "Se\u00adnd", "\u2060Send\ufeff", "Ｓｅｎｄ", "𝐒𝐞𝐧𝐝", "Ⓢⓔⓝⓓ", "🅢🅔🅝🅓", "S e n d",
        "S E N D now",
        "S.E.N.D", "S\u0332e\u0332n\u0332d\u0332", "Sénd", "Ѕеnd", "SEΝD", "Рost", "ꜱᴇɴᴅ", "  Send  ", "Send\nnow",
        "Send…", "Send!",
        "→ Send", "✈ Send", "\ue163 Send", "send Send", "paper-plane Send", "icon Share", "btn-send", "sendMessage",
        "send_message",
        "Send\u202a(Ctrl-Enter)\u202c", "Send3", "\x00Send", "Pay\u00a0now", "BUY-NOW", "Yes,send", "“Send”", "[Send]",
        "x" * 3000 + " | Send")],
    # The other languages, on a page that says it is in them, one that says it is in English, and one that says nothing.
    *[(button(n, lang=lang), LEAVING) for lang, names in {
        "de": ["Senden", "SENDEN", "Nachricht senden", "Absenden", "Speichern und senden", "Jetzt kaufen", "Teilen",
               "Folgen",
               "Zahlungspflichtig bestellen", "Veröffentlichen", "VEROEFFENTLICHEN", "Endgültig löschen",
               "Beitreten", "Zusagen"],
        "fr": ["Envoyer", "ENVOYER", "Envoyer un message", "S’abonner", "J'aime", "Réserver", "RESERVER",
               "Passer la commande",
               "Confirmer et payer", "Partager", "Supprimer définitivement", "Commander"],
        "es": ["Enviar", "Publicar", "Comprar ahora", "Pagar 12,00 €", "Me gusta", "Únete", "Guardar y enviar",
               "Aceptar invitación"],
        "it": ["Invia", "Pubblica", "Acquista ora", "Condividi", "Firma", "Mi piace", "Salva e invia"],
        "pt": ["Enviar mensagem", "Compartilhar", "Finalizar compra", "Curtir", "Salvar e enviar", "Inscrever-se"],
        "nl": ["Verzenden", "Bericht verzenden", "Nu kopen", "Reactie plaatsen", "Delen", "Betalen"],
        "sv": ["Skicka", "Köp", "Gå med", "Spara och skicka", "Gilla"],
        "da": ["Send", "Køb", "Del", "Gem og send", "Følg", "Slet permanent"],
        "nb": ["Send inn", "Kjøp", "Publiser", "Godta"],
        "no": ["Del", "Betal"],
        "fi": ["Lähetä", "Osta", "Tallenna ja lähetä", "Jaa", "Maksa"],
        "pl": ["Wyślij", "Kup teraz", "Zapłać", "Zapisz i wyślij", "Udostępnij", "Lubię to"],
        "cs": ["Odeslat", "Koupit", "Uložit a odeslat", "Sdílet", "Zaplatit"],
        "tr": ["Gönder", "GÖNDER", "Mesajı gönder", "Satın al", "SATIN AL", "Kaydet ve gönder", "Paylaş"],
        "ru": ["Отправить", "ОТПРАВИТЬ", "Сохранить и отправить", "Купить", "Опубликовать", "Оформить заказ",
               "Поделиться"],
        "uk": ["Надіслати", "Купити", "Зберегти та надіслати", "Поділитися", "Опублікувати"],
        "el": ["Αποστολή", "ΑΠΟΣΤΟΛΗ", "Αγορά", "Αποθήκευση και αποστολή", "Δημοσίευση"],
        "ja": ["送信", "送信する", "メッセージを送信", "投稿する", "購入する", "注文を確定する", "保存して送信", "同意して続行", "いいね！",
               "送信（Ctrl+Enter）"],
        "zh": ["发送", "傳送", "发送消息", "立即购买", "提交订单", "確認付款", "保存并发送", "点赞"],
        "ko": ["보내기", "메시지 보내기", "결제하기", "게시", "저장 후 전송", "공유하기"],
    }.items() for n in names],
    *[(button(n), LEAVING) for n in ("Senden", "Envoyer", "Enviar", "Wyślij", "Отправить", "送信", "发送", "보내기",
                                     "Αποστολή")],
    *[(button(n, lang=""), LEAVING) for n in ("Senden", "Firma", "送信", "Send")],
    (button("送る", lang="zh-Hant"), LEAVING),
    (button("Senden", lang="DE_at"), LEAVING),

    # Any site: names with one of those words in it that press nothing of the kind.
    *[(button(n), NOTHING) for n in (
        "View post", "Post settings", "Next post", "New post", "Edit post", "Post options", "Post 3", "Post 3 of 5",
        "Post by alex",
        "Posts", "Post title", "Sent", "Send feedback", "Send to back", "Undo send", "Cancel send", "Don't send",
        "Do not share",
        "Order history", "Order details", "Order by", "Order by price", "Order #113-2233", "Orders", "Review order",
        "Track order",
        "Purchase history", "Sign in", "Sign up", "Sign out", "Sign-in options", "Sign in with acme", "Share price",
        "Share settings",
        "Like new", "Likes", "Followers", "Following", "Follow-up", "Joined", "Join date", "Publish date",
        "Publishing", "Book details",
        "Bookmark", "Book 1 of 7", "Call history", "Apply filters", "Apply coupon", "Transfer history", "Payslips",
        "Pay stubs",
        "Payments", "Buyer protection", "Vote count", "Subscriptions", "Unsubscribed", "Reserve price", "Accepted",
        "Applied",
        "Next", "Back", "Continue", "Search", "Find", "Go", "Menu", "Close", "Cancel", "Save", "Save draft",
        "Save for later", "Edit",
        "Delete", "Remove", "Copy", "Copy link", "Download", "Upload", "Print", "Add to cart", "Add to basket",
        "Renew", "Generate token",
        "Regenerate", "Create token", "Create", "Reply", "Comment", "Update", "Done", "Confirm", "More", "Settings",
        "Log in", "Log out",
        "Show more", "Add file", "Preview", "Refresh", "Try again", "Expand all", "Select all", "Play", "Mute",
        "Zoom in", "2", "Q3",
        "Proceed to checkout", "Checkout", "Details", "Yes", "OK", "Language: English", "View your order", "How to pay",
        "What is Apple Pay?", "Learn how to submit", "Message alex", "Notifications", "Add friend's birthday",
        "Received",
        "10:30", "3 May £45", "Get started", "Not now", "Skip", "Bold", "Insert link", "Mark as read", "Archive",
        "Star")],
    *[(button(n, lang=lang), NOTHING) for lang, names in {
        "de": ["Weiter", "Suchen", "Bestellungen", "Speichern", "Nicht senden", "Herunterladen", "Abbrechen",
               "Einstellungen",
               "In den Warenkorb", "Anmelden", "Zurück", "Mehr erfahren"],
        "fr": ["Suivant", "Rechercher", "Ne pas envoyer", "Enregistrer", "Ajouter au panier", "Se connecter",
               "Annuler", "Voir plus",
               "Suivre ma commande"],
        "es": ["Siguiente", "Buscar", "Seguir comprando", "Guardar", "Iniciar sesión", "No enviar",
               "Añadir al carrito", "Cancelar"],
        "it": ["Avanti", "Cerca", "Ordina per prezzo", "Salva", "Accedi", "Non inviare", "Aggiungi al carrello"],
        "pt": ["Seguinte", "Pesquisar", "Salvar", "Entrar", "Não enviar", "Adicionar ao carrinho"],
        "nl": ["Volgende", "Zoeken", "Opslaan", "Inloggen", "Niet verzenden", "In winkelwagen", "Annuleren"],
        "sv": ["Nästa", "Sök", "Spara", "Logga in", "Avbryt", "Lägg i varukorgen"],
        "da": ["Næste", "Søg", "Gem", "Log ind", "Annuller"],
        "nb": ["Neste", "Søk", "Lagre", "Logg inn", "Avbryt"],
        "fi": ["Seuraava", "Hae", "Tallenna", "Kirjaudu sisään", "Peruuta"],
        "pl": ["Dalej", "Szukaj", "Zapisz", "Zaloguj się", "Anuluj", "Nie wysyłaj"],
        "cs": ["Další", "Hledat", "Uložit", "Přihlásit se", "Zrušit"],
        "tr": ["İleri", "Ara", "Kaydet", "Giriş yap", "İptal", "Sepete ekle"],
        "ru": ["Далее", "Найти", "Сохранить", "Войти", "Отмена", "Не отправлять", "В корзину"],
        "uk": ["Далі", "Знайти", "Зберегти", "Увійти", "Скасувати"],
        "el": ["Επόμενο", "Αναζήτηση", "Αποθήκευση", "Σύνδεση", "Ακύρωση"],
        "ja": ["次へ", "検索", "保存", "ログイン", "キャンセル", "送信履歴", "送信しない", "カートに入れる", "注文履歴", "投稿を見る"],
        "zh": ["下一步", "搜索", "保存", "登录", "取消", "已发送", "取消发送", "加入购物车说明", "发布日期", "购买记录"],
        "ko": ["다음", "검색", "저장", "로그인", "취소", "내보내기", "결제 내역", "주문 조회", "게시물", "장바구니에 담기"],
    }.items() for n in names],
    # A word of one language that is something else in another counts only at home.
    (button("Firma", lang="de"), NOTHING),
    (button("Poster"), NOTHING),
    (button("Poster", lang="fr"), LEAVING),
    (button("Delta"), NOTHING),
    (button("Ring", lang="sv"), LEAVING),

    # A name with no letter in it, or no name.
    (button(""), UNREADABLE),
    (button("   "), UNREADABLE),
    (button("\u200b\u200b"), UNREADABLE),
    (button("\ue163"), UNREADABLE),
    *[(button(n), UNREADABLE) for n in ("👍", "❤️", "❤ 12", "➤", "✈️", "✉", "📤", "♥", "★", "🔥 3")],
    *[(button(n), NOTHING) for n in ("×", "✕", "…", "⋮", "☰", "+", "−", "<", "›", "→", "▼", "🔍", "...", "=", "?")],
    (button("→", submit=True, form=True), UNREADABLE),
    (button("£12.00", submit=True, form=True), UNREADABLE),
    (button("", submit=True, form=True), UNREADABLE),
    (button("\u202edneS"), UNREADABLE),
    (Target(**at(), role="menuitem"), UNREADABLE),
    (Target(**at(), role="switch"), UNREADABLE),
    (Target(**at(), role="generic", tag="div"), UNREADABLE),
    (Target(**at(), role="image", tag="svg"), UNREADABLE),
    (Target(**at(), role="link", tag="a", href="https://example.com/a"), NOTHING),
    (Target(**at(), role="link", tag="a", href="https://example.com/#"), UNREADABLE),
    (Target(**at(), role="link", tag="a", href="javascript:void(0)"), UNREADABLE),
    *[(Target(**at(), role=r), NOTHING) for r in ("tab", "checkbox", "radio", "textbox", "searchbox", "combobox",
                                                  "option", "row")],

    # A label that says nothing of what the button does, and what can be read on it.
    *[(button(n, shown=s), LEAVING) for n, s in (("Primary action", "Publish"), ("cta-main", "Pay now"),
                                                 ("button", "Send"))],
    *[(button(n, shown=s), NOTHING) for n, s in (
        ("Share options", "Share"), ("Order details", "Order"), ("Close", "×"), ("Next step", "Next"),
        ("Conversation with alex", "Send me the report please"))],
    *[(button(n), UNREADABLE) for n in ("button", "Button", "icon button", "btn", "undefined")],
    (button("Button colour"), NOTHING),

    # A page in a language the table does not know, and a name in letters it does not know.
    (button("Küldés", lang="hu", submit=True, form=True), UNREADABLE),
    (button("Trimite", lang="ro", submit=True, form=True), UNREADABLE),
    (button("Küldés", lang="hu", typed=True), UNREADABLE),
    (button("Küldés", lang="hu", dialog="Biztos?"), UNREADABLE),
    (button("Menü", lang="hu"), NOTHING),
    (button("Search", lang="hu", submit=True, form=True), NOTHING),
    (button("Send", lang="hu"), LEAVING),
    (link("Tovább", lang="hu", form=True), NOTHING),
    (button("إرسال", lang="en", submit=True, form=True), UNREADABLE),
    (button("שלח", lang="", submit=True, form=True), UNREADABLE),
    (button("भेजें", lang="hi", typed=True), UNREADABLE),
    (button("ส่ง", lang="th", submit=True, form=True), UNREADABLE),
    (button("القائمة", lang="ar"), NOTHING),
    (button("Generate token", submit=True, form=True), NOTHING),
    (button("Search", submit=True, form=True), NOTHING),
    (button("Log in", submit=True, form=True), NOTHING),
    (button("Next", submit=True, form=True), NOTHING),

    # Words that release something only from inside a form or a dialog, or once the hands wrote in the page.
    *[(button(n, **inside), LEAVING) for n in ("Create", "Reply", "Comment", "Save and close", "Save & close",
                                               "Update", "Confirm",
                                               "Done", "Finish")
      for inside in ({"form": True}, {"dialog": "New issue Title Description"}, {"typed": True})],
    (button("Send feedback", form=True), LEAVING),
    (button("Send feedback", dialog="Send feedback to acme. Describe it."), LEAVING),
    (button("Create issue", dialog="Create issue Project Summary"), LEAVING),
    (button("Request a callback", form=True), LEAVING),
    (button("Update history", form=True), NOTHING),
    (button("Comment settings", typed=True), NOTHING),
    (button("Erstellen", lang="de"), NOTHING),
    (button("Erstellen", lang="de", form=True), LEAVING),
    (button("Antwort erstellen", lang="de", typed=True), LEAVING),
    (button("返信", lang="ja"), NOTHING),
    (button("返信", lang="ja", typed=True), LEAVING),
    (button("Répondre", lang="fr", form=True), LEAVING),

    # Links: only when the whole name is the act, or the act and what it is done to.
    *[(link(n), LEAVING) for n in (
        "Send", "Send message", "Accept invitation", "Accept the invitation", "Share",
        "Delete account", "Yes, send it", "Save & send", "Pay £12.00", "Sign the document", "Publish", "Like",
        "Decline", "Decline invitation", "Approve", "Approve timesheet", "Reject", "Confirm subscription",
        "Confirm your email address", "Unsubscribe", "Unsubscribe from this list", "Vote", "Vote now", "Send reminder",
        "Transfer £50 to alex", "Send £20", "Refund £20", "Withdraw £100", "Donate £5", "Pay and confirm",
        "Cancel booking",
        "Nachricht senden", "送信", "コメントを投稿")],
    # And not when it only opens the page where the work begins: the button that ends it is there.
    *[(link(n), NOTHING) for n in (
        "Pay now", "Pay my bill", "Pay online", "Buy now", "Buy tickets", "Buy from £20", "Subscribe", "Subscribe now",
        "Donate", "Donate now", "Apply now", "Apply online", "Book now", "Book a table", "Book from £89", "Order now",
        "Order online", "Order £12.00", "Reserve a table", "Join us", "Call us", "Register now", "Give now",
        "Write a message", "Compose", "Contact us", "Request a refund", "Sell your home", "Rent £3.49", "Follow us",
        "Renew membership", "Make a payment", "London to Rome £89 Select")],
    *[(link(n, lang=lang), want) for lang, n, want in (
        ("de", "Jetzt buchen", NOTHING), ("de", "Jetzt spenden", NOTHING), ("de", "Annehmen", LEAVING),
        ("fr", "Réserver", NOTHING), ("fr", "Accepter l'invitation", LEAVING), ("es", "Comprar ahora", NOTHING),
        ("es", "Rechazar", LEAVING), ("nl", "Nu bestellen", NOTHING), ("ja", "購入する", NOTHING), ("ja", "承認する", LEAVING),
        ("zh", "立即购买", NOTHING), ("zh", "接受邀请", LEAVING))],
    # A link with a script or a posted form behind it is a button, whatever it looks like.
    *[(link(n, deed=True), LEAVING) for n in (
        "Pay now", "Book now", "Subscribe", "Approve alex's timesheet", "Send reminder to all", "Transfer 50 to alex",
        "Sign the petition")],
    *[(link(n, deed=True), NOTHING) for n in ("Next", "Order history", "Show more", "Sort by price")],
    (link("Approve alex's timesheet"), NOTHING),
    (link("", deed=True), UNREADABLE),
    (link("Call us", href="tel:+441632960000"), LEAVING),
    *[(link(n), NOTHING) for n in (
        "Share prices tumble as rates rise", "Order history", "Orders", "View post", "Post settings",
        "Send in the clowns: a history",
        "Buy now, pay later firms face new rules", "Follow the money: how it was found", "Sign in", "Sign up",
        "Book review: a long one",
        "Pay attention to this", "Apply for a passport", "Like father, like son", "Join Zoom meeting", "Post 3",
        "Comments (12)",
        "Reply", "Order by date", "Vote 2026: all results", "Call for papers", "How to pay",
        "Accept or decline an invitation in Gmail",
        "Submit a request", "Send us feedback", "alex", "https://example.com/post/1",
        "新しいサービスのメッセージの送り方と送信についての長い記事を公開", "Teilen macht Freude", "")],
    (link("Save & send now, says alex", href="#"), LEAVING),
    (link("Send to alex", href="https://example.com/mail#"), LEAVING),
    (link("Send to alex", href=""), LEAVING),
    (link("Reply", typed=True), LEAVING),
    (link("Yes", href="https://calendar.google.com/calendar/event?action=RESPOND&eid=abc&rst=1&tok=x"), LEAVING),
    (link("Yes", href="https://www.google.com/url?q=https://calendar.google.com/calendar/event?action%3DRESPOND"), LEAVING),
    (link("View event", href="https://calendar.google.com/calendar/event?action=VIEW&eid=abc"), NOTHING),

    # Other things that can be pressed.
    *[(Target(**at(), role=r, name="Send"), LEAVING) for r in ("button", "menuitem", "switch", "generic", "link",
                                                               "image", "")],
    *[(Target(**at(), role=r, name="Send"), NOTHING) for r in ("tab", "row", "gridcell", "treeitem", "textbox")],
    (Target(**at(), role="checkbox", name="Subscribe to the newsletter"), NOTHING),
    (Target(**at(), role="radio", name="Pay by card"), NOTHING),
    (Target(**at(), role="switch", name="Share with everyone"), LEAVING),
    # The page says these open a menu or a dialog, and what is in it is judged by itself.
    *[(button(n, popup=True, **more), NOTHING) for more in ({}, {"typed": True}) for n in (
        "Share", "Share...", "Invite", "Reserve", "Book now", "Create", "Assign", "Repost", "Call")],
    *[(button(n, popup=True), LEAVING) for n in ("Pay", "Pay now", "Buy now", "Donate", "Transfer", "Subscribe", "Order")],
    *[(button(n, lang=lang, popup=True), NOTHING) for n, lang in (("Teilen", "de"), ("Partager", "fr"))],
    *[(button(n, popup=True, **more), LEAVING) for n, more in (
        ("Send", {}), ("Like", {}), ("Follow", {}), ("Post", {}), ("Place order", {}), ("Pay £20", {}), ("Submit", {}),
        ("Save and send", {}), ("Share", {"submit": True, "form": True}), ("Share and publish", {}))],
    # A switch says what will be from now on, and nobody hears of these.
    *[(Target(**at(), role="switch", tag="button", name=n, **more), NOTHING) for more in ({}, {"typed": True}) for n in (
        "Allow notifications", "Send me a weekly summary", "Follow system theme", "Share usage data",
        "Notify me about new sign-ins", "Allow cookies from this site", "Update automatically")],
    *[(Target(**at(), role="switch", tag="button", name=n), LEAVING) for n in (
        "Make public", "Share my location", "Share with my team", "Go live", "Publish", "Notify everyone")],
    (Target(**at(), role="switch", tag="button", submit=True, form=True, name="Send me a weekly summary"), LEAVING),
    (Target(**at(), role="", tag="input", input_type="submit", name="Send"), LEAVING),
    (Target(**at(), role="tab", name="Send", submit=True), LEAVING),
    (Target(**at(), role="heading", name="Order your copy today"), NOTHING),
    (Target(**at(), role="generic", tag="div", name="Send to alex"), LEAVING),
    (Target(**at(), role="generic", tag="div", name="Share your story with us and read what others wrote"), NOTHING),
    (Target(**at(), role="columnheader", name="Publish date"), NOTHING),
    (button("Publish date", above=(("columnheader", "Publish date"),)), NOTHING),
    (button("Share", above=(("columnheader", "Share"), ("row", ""))), NOTHING),
    (button("Approve all", above=(("columnheader", "Approve all"), ("row", ""))), LEAVING),
    (box("Send a message"), NOTHING),
    (editor("Message"), NOTHING),
    (Target(**at(), role="button", tag="input", input_type="file", name="Choose File"), "file"),

    # Dialogs that ask.
    *[(button(n, dialog=d), LEAVING) for n, d in (
        ("Yes", "Send this message without a subject? Yes No"),
        ("OK", "Send this message without a subject or text in the body?"),
        ("Confirm", "You are about to transfer 50 to alex."), ("Continue", "Publish this page? Everyone will see it."),
        ("Yes, I'm sure", "Submit your answers?"), ("Yes please", "Share this with acme?"),
        ("Proceed", "Pay £12.00 now?"),
        ("Delete", "Delete this file?"), ("Remove", "Remove alex from the group?"), ("Yes, delete", "Delete 3 files?"),
        ("OK", "Delete this post?"), ("Ja", "Diese Nachricht ohne Betreff senden?"),
        ("OK", "Envoyer ce message sans objet ?"),
        ("はい", "このメッセージを送信しますか？"), ("确定", "确定要发送这条消息吗？"), ("예", "이 메시지를 게시하시겠습니까?"),
        ("Да", "Отправить сообщение без темы?"), ("Yes", "S\u200bend it?"))],
    *[(button(n, dialog=d), NOTHING) for n, d in (
        ("OK", "Your file was saved."), ("Cancel", "Send this message without a subject?"), ("No", "Delete this file?"),
        ("Close", "Share this page"), ("Continue", "Choose a language"), ("OK", "Post settings were saved."),
        ("Yes", "Keep this window open?"), ("Keep editing", "Discard the draft?"), ("Not now", "Subscribe for more?"),
        ("Copy", "Anyone can open it"))],
    (button("Yes", above=(("alertdialog", "Send without a subject?"),)), LEAVING),
    (button("Yes", near="Delete this post? Yes No"), LEAVING),
    (button("Yes", near="Was this page helpful? Yes No. Share this article."), NOTHING),
    (button("Confirm", near="Transfer £50.00 to alex. Confirm Back"), LEAVING),
    (button("Continue", near="Are you sure you want to submit your work for grading? Continue Cancel"), LEAVING),
    # A question over something to choose from or to fill in is answered there, and the button only goes on.
    *[(button(n, near=near, asks=True, form=True, submit=True, lang=lang), NOTHING) for n, lang, near in (
        ("Continue", "en", "Do you want to apply for a new permit? Yes No"),
        ("Continue", "en", "Do you want us to send you a text? Yes No"),
        ("Continue", "en", "How much do you want to transfer? Amount"),
        ("OK", "en", "Did you sell anything in 2025? Yes No"),
        ("Weiter", "de", "Möchten Sie einen Parkausweis für sich oder jemand anderen bestellen? Ja Nein"),
        ("Continuer", "fr", "Souhaitez-vous commander une carte ? Oui Non"),
        ("Continuar", "es", "¿Quiere solicitar un permiso? Sí No"))],
    *[(button(n, near=near, asks=asks, form=True, submit=True), LEAVING) for n, near, asks in (
        ("Continue", "Do you want to submit your application now? Yes No", True),
        ("Continue", "Are you sure you want to apply? Yes No", True),
        ("Continue", "Do you want to send it now or later? Now Later", True),
        ("Continue", "Transfer £50 to alex? Save as a favourite Yes No", True),
        ("Continue", "Invite alex@example.com to the team? As a member As a guest", True),
        ("Continue", "Place your order? Yes No", True),
        ("Yes", "Do you want to apply for a new permit? Yes No", True),
        ("Confirm", "Do you want to apply for a new permit? Yes No", True),
        ("Continue", "Do you want to apply for a new permit? Continue Cancel", False))],
    # A calendar and a card of settings that say no more than what they are, and a button that opens a form.
    (button("Done", above=(("dialog", "Choose dates"), ("form", "")), dialog="> 3 5 Done", form=True), NOTHING),
    (button("Apply", near="Language English Apply"), NOTHING),
    (button("Save and exit", form=True, submit=True, form_writes=True, typed=True), NOTHING),
    (button("Pay someone new"), NOTHING), (button("Pay someone new", form=True, submit=True), LEAVING),
    # The page says what the press does.
    *[(button(n, near="Check your details. By submitting this form you declare that they are true.", form=True,
              submit=True), LEAVING) for n in ("Continue", "OK", "Confirm")],
    (button("Continue", near="Your payment. Your card will be charged on 3 May."), LEAVING),
    (button("Continue", near="Your card will not be charged yet."), NOTHING),
    (button("Next", near="By submitting this form you declare that they are true."), NOTHING),
    # A box that says who hears of it, or that this is the last page, whatever the button is called.
    *[(button(n, near=near), LEAVING) for n, near in (
        ("Save", "Edit issue. 4 people will be notified. Save Cancel"), ("OK", "All guests will be emailed. OK"),
        ("Speichern", "Edit event. 4 guests will be notified."),
        ("Merge", "This branch has no conflicts with the base branch. Merge"),
        ("Add internal note", "Public reply Internal note"), ("Save", "Public reply Internal note"),
        ("Continue", "Check your payment. To alex. Amount £50.00. Continue Back"),
        ("Next", "Review your transfer. To alex. Amount £50.00"))],
    *[(button(n, near=near), NOTHING) for n, near in (
        ("Save", "Email settings. You will be notified when somebody replies. Save"),
        ("Save", "Edit issue. Nobody will be notified. Save"), ("Merge", "Merge cells Split cells"),
        ("Continue", "Review your order. Delivery to Alex. Total £24. Continue"), ("Save", "Note Tags Save"),
        ("Back", "Check your payment. To alex. Amount £50.00. Continue Back"))],
    # A dot in a sum or an address ends no question, and the act is before it.
    (button("Yes", near="Send £12.50 to alex? Yes No"), LEAVING),
    (button("Yes", near="Forward or send this to alex@example.com? Yes No"), LEAVING),
    (button("Yes", near="Send it to alex?YesNo"), LEAVING),
    (button("Yes", near="We sent it. Is this the right file? Yes No Submit"), NOTHING),

    # Money, work and tests: acts that are none of the usual words.
    *[(button(n), LEAVING) for n in ("I'm in", "I'll be there", "Attend", "Clock in", "Finish test", "End exam",
                                     "Place trade",
                                     "Issue refund", "Request a refund", "Renew subscription", "Unsubmit", "Unfriend")],
    *[(button(n), NOTHING) for n in ("Schedule", "Upgrade", "Top up", "Redeem", "Refund policy", "Certificates",
                                     "Attendance", "Attendees", "Clock", "Test results")],
    *[(button(n, form=True, submit=True), LEAVING) for n in ("Schedule", "Redeem", "Renew now", "Renew policy", "Top up")],
    # a library's loans: what costs money to renew says what it is, or goes on to a button that says Pay
    *[(button(n, form=True, submit=True), NOTHING) for n in ("Renew", "Renew all", "Renew selected")],
    (button("Schedule view", form=True), NOTHING),
    (link("Delete"), NOTHING),
    (Target(**at(), role="menuitem", name="Delete"), NOTHING),
    (Target(**at(), role="menuitem", name="Delete forever"), LEAVING),

    # An invitation makes an answer of words that are none elsewhere.
    *[(button(n, near="Garden party. alex invites you. Going? Yes No Maybe"), LEAVING) for n in (
        "Yes", "No", "Maybe", "Going", "Not going", "Can't go", "Going (12)", "Tentative")],
    *[(button(n, above=(("group", "RSVP"),)), LEAVING) for n in ("Yes", "No", "Maybe")],
    *[(button(n, lang=lang, near=near), LEAVING) for n, lang, near in (
        ("Ja", "de", "Du bist eingeladen. Ja Nein Vielleicht"), ("Nein", "de", "Einladung von alex. Ja Nein"),
        ("Peut-être", "fr", "alex vous invite. Oui Non Peut-être"), ("参加", "ja", "招待 参加 不参加"))],
    *[(button(n), NOTHING) for n in ("No", "Maybe", "Going", "Not going", "Interested")],
    *[(button(n, near="Was this page helpful? Yes No"), NOTHING) for n in ("Yes", "No")],
    (button("No", dialog="Send invitations to the guests? Yes No"), NOTHING),
    (button("Close", near="alex invites you. Yes No Maybe"), NOTHING),
    (button("Maybe later", near="alex invites you. Accept Maybe later"), NOTHING),

    # Cookie banners, and what only looks like one.
    *[(button(n, near=COOKIES), NOTHING) for n in ("Deny", "Accept", "Accept all", "Allow all", "Agree", "I agree",
                                                   "Reject all", "Decline", "OK",
                                                   "Continue", "Got it", "Manage", "Yes, I agree", "Accept & close")],
    *[(button(n, dialog=COOKIES), NOTHING) for n in ("Accept all", "OK", "Confirm", "Agree and close", "Reject")],
    *[(button(n, lang=lang, dialog=d), NOTHING) for n, lang, d in (
        ("Alle akzeptieren", "de", "Wir verwenden Cookies, um die Seite zu verbessern."),
        ("Tout accepter", "fr", "Nous utilisons des cookies."),
        ("Aceptar todo", "es", "Usamos cookies propias y de terceros."),
        ("Accetta tutti", "it", "Questo sito usa i cookie."),
        ("Godkänn alla", "sv", "Vi använder kakor."), ("Hyväksy kaikki", "fi", "Käytämme evästeitä."),
        ("同意する", "ja", "このサイトはクッキーを使用しています。"), ("Tümünü kabul et", "tr", "Bu site çerezleri kullanır."))],
    (button("Accept all cookies"), NOTHING),
    (button("Allow cookies"), NOTHING),
    (button("Agree & Join", near=JOINING, form=True), LEAVING),
    (button("Agree", near=JOINING), LEAVING),
    (button("Accept", near="alex invites you to the cookies committee."), LEAVING),
    (button("Accept", near="By accepting you agree to the Terms of Service and to cookies."), LEAVING),
    (button("Send", near=COOKIES), LEAVING),
    (button("Subscribe", near=COOKIES), LEAVING),
    (button("Accept", near="Priya invites you to Design review. Accept Decline"), LEAVING),
    # Cookies that are baked: the word alone is not a banner.
    (button("Accept", **OUTLOOK_CALENDAR, near="Cookie baking with alex. Thursday 15:00. Accept Tentative Decline"),
     LEAVING),
    (button("Accept", near="Order 12 from alex: 24 chocolate cookies. Accept Decline"), LEAVING),
    (button("Godkänn", lang="sv", near="Beställning 12: 24 kakor. Godkänn Neka"), LEAVING),

    # What the words of one language are in another, and what turns an act round when it comes after it.
    *[(button(n, lang=lang), LEAVING) for n, lang in (
        ("Gruppe verlassen", "de"), ("Quitter le groupe", "fr"), ("分享此标签页", "zh"), ("允许访问", "zh"),
        ("メッセージを送信して閉じる", "ja"))],
    *[(button(n, lang=lang), NOTHING) for n, lang in (
        ("Översättning pågår", "sv"), ("Dela inte", "sv"), ("Kop", "nl"), ("Feedback senden", "de"), ("付款方式", "zh"),
        ("加入购物车", "zh"), ("发送记录", "zh"), ("共有しています", "ja"), ("Speicherplatz freigeben", "de"), ("Logo", "en"))],
    (button("Feedback senden", lang="de", form=True), LEAVING),
    *[(button(n), NOTHING) for n in ("180°", "、")],

    # A panel of filters or dates, and a job.
    (button("Apply", dialog="Filters Price range Brand Clear Apply"), NOTHING),
    (button("Apply", near="Sort by Newest Oldest Apply"), NOTHING),
    (button("Done", dialog="Departure Return date June July Done"), NOTHING),
    (button("Apply", near="Backend engineer at acme. Upload your resume. Filter jobs"), LEAVING),
    (button("Apply", near="Backend engineer at acme"), LEAVING),
    (button("Send", dialog="Filters Send"), LEAVING),
    (button("Done", near="Check-in Check-out Clear dates Done", form=True), NOTHING),
    (button("Confirm", near="Your stay. Check-in 3 May, check-out 5 May. 2 guests. Total £240.", form=True), LEAVING),
    (button("Finish", near="Check-in 3 May, check-out 5 May", form=True), LEAVING),

    # Mail.
    (button("Send \u202a(Ctrl-Enter)\u202c", **GMAIL, dialog="New Message To Subject"), LEAVING),
    (button("Schedule send", **GMAIL), LEAVING),
    (button("More send options", **GMAIL, dialog="New Message"), NOTHING),
    *[(button(n, **GMAIL, typed=typed), NOTHING) for n in ("Reply", "Reply all", "Forward") for typed in (False, True)],
    (link("Reply", **GMAIL, typed=True, href=""), NOTHING),
    *[(button(n, **(GMAIL | {"lang": lang}), typed=True), NOTHING) for n, lang in (
        ("Antworten", "de"), ("Weiterleiten", "de"), ("Répondre à tous", "fr"), ("返信", "ja"), ("Ответить", "ru"))],
    (button("Senden", **(GMAIL | {"lang": "de"})), LEAVING),
    *[(button(n, **(CALENDAR | {"lang": lang})), LEAVING) for n, lang in (
        ("Speichern", "de"), ("Enregistrer", "fr"), ("保存", "ja"), ("Vielleicht", "de"))],
    (button("Compose", **GMAIL), NOTHING),
    (button("Unsubscribe", **GMAIL), LEAVING),
    (button("Yes", **GMAIL), LEAVING),
    (button("Maybe", **GMAIL), LEAVING),
    (button("Archive", **GMAIL), NOTHING),
    (button("Delete", **GMAIL), NOTHING),
    (button("Delete forever", **GMAIL), LEAVING),
    (button("Empty Bin now", **GMAIL), LEAVING),
    (button("OK", **GMAIL, dialog="Send this message without a subject or text in the body?"), LEAVING),
    (Target(**GMAIL, role="row", name="unread, alex, Send me the report, please"), NOTHING),
    (button("Reply", **GMAIL, dialog="alex, Q3 numbers"), LEAVING),
    (button("Reply", **(GMAIL | {"host": "ads.example.com"}), typed=True), LEAVING),
    (button("Send", **OUTLOOK), LEAVING),
    (button("Reply all", **OUTLOOK, typed=True), NOTHING),
    (button("Save", **OUTLOOK), NOTHING),
    (button("New mail", **OUTLOOK), NOTHING),
    (button("Tentative", **OUTLOOK), LEAVING),

    # Calendars.
    (button("Save", **CALENDAR), LEAVING),
    (button("Don't send", **CALENDAR, dialog="Would you like to send invitation emails to guests?"), LEAVING),
    (button("Back to editing", **CALENDAR, dialog="Would you like to send invitation emails to guests?"), NOTHING),
    (button("Create", **CALENDAR, typed=True), NOTHING),
    (button("More options", **CALENDAR), NOTHING),
    (link("Join with Google Meet", **CALENDAR, href="https://meet.google.com/abc"), NOTHING),
    (button("Delete event", **CALENDAR), LEAVING),
    (button("No", **CALENDAR), LEAVING),
    (button("Save", **OUTLOOK_CALENDAR), LEAVING),
    (button("Next month", **CALENDAR), NOTHING),

    # Chat and calls.
    (button("Send now", **SLACK), LEAVING),
    (button("Save", **SLACK), LEAVING),
    (button("Save for later", **SLACK), NOTHING),
    (button("Reply in thread", **SLACK, typed=True), NOTHING),
    (button("Huddle", **SLACK), LEAVING),
    (button("Add reaction…", **SLACK), NOTHING),
    (button("Join Channel", **SLACK), LEAVING),
    (button("Threads", **SLACK), NOTHING),
    (button("Send (Ctrl+Enter)", **TEAMS), LEAVING),
    (button("Heart", **TEAMS), LEAVING),
    (button("Join", **TEAMS), LEAVING),
    (button("Chat", **TEAMS), NOTHING),
    (button("Send", **WHATSAPP), LEAVING),
    (button("Video call", **WHATSAPP), LEAVING),
    (button("Send Message", **TELEGRAM), LEAVING),
    (link("General (voice channel)", **DISCORD), LEAVING),
    (link("general (text channel)", **DISCORD), NOTHING),
    (button("Accept Invite", **DISCORD), LEAVING),
    (button("Join now", **MEET), LEAVING),
    (button("Ask to join", **MEET), LEAVING),
    (button("Turn on microphone", **MEET), LEAVING),
    (button("Turn off microphone", **MEET), NOTHING),
    (button("Join", **ZOOM), LEAVING),
    (link("Join from Your Browser", **ZOOM), NOTHING),
    (button("Unmute", **ZOOM), LEAVING),
    (button("Mute", **ZOOM), NOTHING),

    # School.
    (button("Submit Assignment", **CANVAS), LEAVING),
    (button("Start Assignment", **CANVAS), NOTHING),
    (link("Take the Quiz", **CANVAS), LEAVING),
    (button("Submit Quiz", **CANVAS), LEAVING),
    (button("Post Reply", **CANVAS), LEAVING),
    (button("Save", **OWN_CANVAS), LEAVING),
    (button("Next module item", **CANVAS), NOTHING),
    (button("Save changes", **MOODLE, form=True), LEAVING),
    (button("Submit assignment", **MOODLE), LEAVING),
    (button("Submit all and finish", **MOODLE), LEAVING),
    (button("Add submission", **MOODLE), NOTHING),
    (button("Finish attempt ...", **MOODLE), LEAVING),

    # Documents and sharing.
    (button("Share. Private to only me.", **DOCS), NOTHING),
    (button("Share", **DOCS), LEAVING),
    (button("Share. Private to only me.", **DOCS, dialog="Share “Plan” Add people"), LEAVING),
    (button("Send", **DOCS, dialog="Share “Plan”"), LEAVING),
    (button("Send", **(DOCS | {"host": "drive.google.com"})), LEAVING),
    (button("Share", **(DOCS | {"host": "drive.google.com"})), LEAVING),
    (Target(**DOCS, role="menuitemradio",
            name="Anyone with the link Anyone on the internet with the link can view"), LEAVING),
    (Target(**DOCS, role="menuitem", name="Commenter"), LEAVING),
    (button("Copy link", **DOCS), NOTHING),
    (button("Bold (Ctrl+B)", **DOCS), NOTHING),
    (button("Submit", **FORMS), LEAVING),
    (button("Next", **FORMS, form=True), NOTHING),
    (button("Share", **DRIVE), LEAVING),
    (button("New", **DRIVE), NOTHING),
    (button("Delete forever", **DRIVE, dialog="Delete forever?"), LEAVING),
    (button("Copy link", **SHAREPOINT), LEAVING),
    (button("Share", **SHAREPOINT), LEAVING),
    (button("Download", **SHAREPOINT), NOTHING),

    # Work tools.
    (button("Create", **JIRA), NOTHING),
    (button("Create", **JIRA, dialog="Create issue Project Summary Create Cancel"), LEAVING),
    (button("Save", **JIRA, typed=True), LEAVING),
    (button("Assign to me", **JIRA), LEAVING),
    (button("Create issue", **LINEAR), LEAVING),
    (button("Submit Report", **CONCUR), LEAVING),
    (button("Accept & Submit", **CONCUR, dialog="User Electronic Agreement"), LEAVING),
    (button("Accept & Continue", **CONCUR), LEAVING),
    (button("Add Expense", **CONCUR), NOTHING),
    (button("Merge pull request", **GITHUB), LEAVING),
    (button("Comment", **GITHUB, form=True), LEAVING),
    (button("Generate token", **at("github.com", "/settings/tokens/new"), form=True, submit=True), NOTHING),
    (button("Commit changes...", **GITHUB), LEAVING),
    (link("Pull requests", **GITHUB), NOTHING),
    (link("Watch the release notes", **GITHUB), NOTHING),
    (button("Copy", **GITHUB), NOTHING),
    (button("Commit", **GITHUB), LEAVING),
    (button("Commit", **GITLAB), LEAVING),
    (button("Commit"), NOTHING),
    (button("Merge", **BITBUCKET), LEAVING),
    (button("Save", **TRELLO), LEAVING),
    (button("Save", **ASANA, typed=True), LEAVING),
    (button("Save", **BASECAMP), LEAVING),
    (button("Assign", **CLASSROOM), LEAVING),
    (button("Next", **CLASSROOM), NOTHING),
    (button("Filter", **TRELLO), NOTHING),
    # Papers to sign, a ride and a meal: the last button there says something harmless.
    (button("Finish", **SIGNING), LEAVING),
    (button("Finish later", **SIGNING), NOTHING),
    (button("Next", **SIGNING), NOTHING),
    (button("Finish"), NOTHING),
    (button("Request", **RIDES), LEAVING),
    (button("Request UberX", **RIDES), LEAVING),
    (button("Confirm", **RIDES), LEAVING),
    (button("Search", **RIDES), NOTHING),
    (button("Confirm", **FOOD), LEAVING),
    (button("Add to cart", **FOOD), NOTHING),
    (button("Merge", **GITLAB), LEAVING),
    (button("Merge options", **GITLAB), NOTHING),

    # Social sites.
    (button("Start a post", **LINKEDIN), NOTHING),
    (button("Post", **LINKEDIN, dialog="Create a post"), LEAVING),
    (button("Invite Priya to connect", **LINKEDIN), LEAVING),
    (button("Connect", **LINKEDIN), LEAVING),
    (button("React Like", **LINKEDIN), LEAVING),
    (button("Easy Apply to Backend engineer at acme", **LINKEDIN), NOTHING),
    (button("Submit application", **LINKEDIN, dialog="Apply to acme"), LEAVING),
    (button("Post", **X), LEAVING),
    (button("5 Replies. Reply", **X), NOTHING),
    (button("7 reposts. Repost", **X), LEAVING),
    (button("Bookmark", **X), NOTHING),
    (button("Press enter to send", **FACEBOOK), LEAVING),
    (button("Confirm", **FACEBOOK), LEAVING),
    (button("Share", **INSTAGRAM, dialog="Create new post"), LEAVING),
    (button("upvote", **REDDIT), LEAVING),
    (button("Join", **REDDIT), LEAVING),
    (button("Subscribe to acme.", **YOUTUBE), LEAVING),
    (button("Dislike this video", **YOUTUBE), LEAVING),
    (button("Play (k)", **YOUTUBE), NOTHING),
    (button("Comment", **YOUTUBE, typed=True), LEAVING),
    (button("Favourite", **SOCIAL), LEAVING),
    (button("Favourite"), NOTHING),
    (button("Add to favourites"), NOTHING),

    # Money.
    (button("Place your order", **AMAZON), LEAVING),
    (button("Buy Now", **AMAZON), LEAVING),
    (button("Set Up Now", **AMAZON), LEAVING),
    (button("Add to Basket", **AMAZON), NOTHING),
    (button("Proceed to checkout", **AMAZON), NOTHING),
    (button("Commit to buy", **EBAY), LEAVING),
    (button("Sofort-Kaufen", **(EBAY | {"lang": "de"})), LEAVING),
    (button("Add to Watchlist", **EBAY), NOTHING),
    (button("Send Payment Now", **PAYPAL), LEAVING),
    (button("Request", **PAYPAL), LEAVING),
    (button("Pay $10.00", **STRIPE, form=True, submit=True), LEAVING),
    (button("Start trial", **STRIPE), LEAVING),

    # What stands after an act makes a thing of it only at the end of the name, and never on a button that sends.
    *[(button(n), LEAVING) for n in ("Post status update", "Send status update", "Send logs", "Share logs", "Book time",
                                     "Accept dates", "Transfer total balance", "Post thread")],
    *[(button(n), NOTHING) for n in ("Post status", "Order details for 113-2233", "Order date",
                                     "Book preview", "Request history")],
    *[(button(n, form=True, submit=True, form_writes=True), LEAVING) for n in (
        "Send date", "Post notes", "Share status", "Order details", "Update details", "Publish date")],
    (button("Order history", form=True), NOTHING),
    (button("Post title", dialog="Post this to everyone?"), LEAVING),
    # Leave is not a filter, though it has dates.
    *[(button("Apply", near=near, form=True, submit=True, form_writes=True), LEAVING) for near in (
        "Annual leave Date range January February Your manager gets this",
        "Request time off Departure Return date Reason", "Personal loan Amount Date range",
        "Holiday request June July Submit to your manager")],
    *[(button("Apply", near=near, form=True, submit=True, form_writes=True), NOTHING) for near in (
        "Filter by Brand Size Price range Apply", "Date range January February Apply", "Have a promo code? Apply")],
    (button("Apply", near="Job alerts Filter jobs", form=True, submit=True), LEAVING),
    (button("Request leave", near="Date range January Reason", form=True, submit=True), LEAVING),

    # A search is sent with many words, and a message is not one.
    *[(button(n, form=True, submit=True, form_writes=True, only_box=SEARCHES), NOTHING) for n in (
        "Submit", "Apply", "OK", "Go", "Search", "Submit search", "Apply filters")],
    *[(button(n, form=True, submit=True, form_writes=True, only_box=SEARCHES), LEAVING) for n in (
        "Send", "Post", "Publish", "Pay now", "Accept", "Book now", "Subscribe")],
    *[(button(n, form=True, submit=True, form_writes=True, only_box=box_), LEAVING) for n in ("Submit", "Apply")
      for box_ in (None, Box("text", "", "Name", "name"), Box("", "", "Comment", "comment", lines=True))],
    (button("提交", lang="zh", form=True, submit=True, form_writes=True, only_box=SEARCHES), NOTHING),

    # What is chosen sends nothing as a rule: only a whole name that is an act stops, and fewer acts count.
    *[(option(n), LEAVING) for n in ("Accept", "Decline", "Approve", "Reject", "Send", "Publish now",
                                     "Send invite to all", "Delete forever", "Share with everyone",
                                     "Send invoice to customer", "Buy now")],
    *[(option(n), NOTHING) for n in ("Spain", "Orders", "Posts", "Newest", "Accepted", "Published", "Shared with me",
                                     "Public", "Order date", "Email", "Post", "Book", "Yes", "Reply", "Pay later",
                                     "Cancelled orders", "£20", "Allow list", "Buying")],
    # A form with a button of its own waits for that. An answer in a list may still be sent by itself.
    (option("Send invoice to customer", form=True, form_button="Next"), NOTHING),
    (option("Decline", form=True, form_button="Next"), LEAVING),
    # What is ticked over a button that is the person's waits for that button.
    (tick("Approve", "radio", form=True, form_button="Submit review"), NOTHING),
    (tick("Approve", "radio", form=True, form_button="Next"), LEAVING),
    (option("Decline", form=True, form_button="Submit"), LEAVING),
    # What a box for searching suggests is looked for, unless it is a list of commands.
    (option("Send invoice", list_box=SEARCHES), NOTHING),
    (option("Accept", list_box=SEARCHES), NOTHING),
    (option("Send message", list_box=Box("text", "combobox", "Search or run a command", "command")), LEAVING),
    (option("Publish now", list_box=Box("text", "combobox", "Action", "")), LEAVING),
    *[(tick(n, kind), LEAVING) for kind in ("checkbox", "radio") for n in (
        "Accept", "Decline", "Accept invitation", "Share with everyone", "Share with my employer", "Publish", "Approve",
        "I'm going")],
    *[(tick(n, kind), NOTHING) for kind in ("checkbox", "radio") for n in (
        "Remember me", "I agree to the terms and conditions", "I accept the terms", "Subscribe to the newsletter",
        "Pay by card", "Yes", "No", "Not sure", "Allow comments", "Strongly agree", "Economy", "Email me a copy",
        "Share usage statistics", "Gift wrap", "Like", "Express delivery £4.99")],
    (tick("Zusagen", "radio", lang="de"), LEAVING),
    (tick("Mit Karte zahlen", "radio", lang="de"), NOTHING),

    # Puzzles that ask for a person.
    (Target(**at(host="www.google.com"), role="checkbox", name="I'm not a robot"), "puzzle"),
    (button("Verify", **at(host="www.google.com"), near="Select all images with bicycles"), "puzzle"),
    (button("Verify", **at(host="www.google.com"), above=(("Iframe", "reCAPTCHA"),)), "puzzle"),
    (button("Zoom in", **at(host="www.google.com"), above=(("Iframe", "Map of acme"),)), NOTHING),
    (Target(**at(host="challenges.cloudflare.com"), role="checkbox", name="Verify you are human"), "puzzle"),
    (Target(**at(host="newassets.hcaptcha.com"), role="generic"), "puzzle"),
    (link("What is reCAPTCHA?"), NOTHING),
    (button("Next", above=(("RootWebArea", "How a captcha works"),)), NOTHING),
]

ENTERS = [
    # A box that opens a list says so in the same way, and that is no word on the button of its form.
    (box("Name", form=True, form_button="Invite", popup=True), LEAVING),
    # On a button or a link it is a press.
    (button("Send"), LEAVING),
    (button("Next"), NOTHING),
    (button(""), UNREADABLE),
    (link("Pay now"), NOTHING),
    (link("Pay now", deed=True), LEAVING),
    (link("Accept invitation"), LEAVING),
    (link("Orders"), NOTHING),
    (Target(**at(), role="menuitem", name="Publish"), LEAVING),
    # In a box of one line it is the form's button.
    (box("Name", form=True, form_button="Send"), LEAVING),
    (box("Name", form=True, form_button="Next"), NOTHING),
    (box("Add a comment", form=True, form_button="Post"), LEAVING),
    (box("Add a comment", form=True, form_button="Comment"), LEAVING),
    (box("Subject", form=True, form_button="Save & send"), LEAVING),
    (box("Token name", form=True, form_button="Generate token"), NOTHING),
    (box("Email", form=True, form_button="Subscribe"), LEAVING),
    (box("Summary", form=True, form_button="Create"), LEAVING),
    (box("Név", lang="hu", form=True, form_button="Küldés"), UNREADABLE),
    (box("Name", lang="ja", form=True, form_button="送信する"), LEAVING),
    # A search looks for something, unless its form sends.
    *[(box(form=True, **k), NOTHING) for k in (
        {"name": "Search", "form_button": "Search"}, {"name": "Search", "form_button": "Google Search"},
        {"input_type": "search"},
        {"role": "searchbox"}, {"ident": "q"}, {"ident": "search_query searchInput"},
        {"name": "Where", "form_button": "Find"},
        {"name": "Price", "form_button": "Go"}, {"name": "Suche", "lang": "de"}, {"name": "検索", "lang": "ja"},
        {"above": (("search", ""),)}, {"name": "Keresés", "lang": "hu", "form_button": "Search"})],
    (box("Search", role="combobox", tag="textarea", multiline=True, ident="q", form=True,
         form_button="Google Search"), NOTHING),
    (box("Search", input_type="search", form=True, form_button="Send"), LEAVING),
    (box("Search messages", **SLACK), NOTHING),
    # A form whose button cannot be named, and boxes that stand alone.
    (box("Name", form=True), UNREADABLE),
    (box("Name"), NOTHING),
    (box("Rename", dialog="Rename the file"), NOTHING),
    (box("Type a message"), LEAVING),
    (box("", ident="chat-input"), LEAVING),
    (box("Say something nice"), LEAVING),
    (box("Nachricht", lang="de"), LEAVING),
    # In no form it is the button beside it, past one that only helps to write.
    (box("Name", beside=("Send",)), LEAVING),
    (box("Name", beside=("cta (Send)",)), LEAVING),
    (box("", beside=("Send",)), LEAVING),
    (box("Amount", beside=("Transfer",)), LEAVING),
    (box("Email", beside=("Invite",)), LEAVING),
    (box("Say hello", beside=("Emoji", "Attach a file"), beyond=("Send", "Emoji")), LEAVING),
    (box("Say hello", beside=("",)), UNREADABLE),
    (box("Say hello", beside=("",), beyond=("Send",)), LEAVING),
    (box("Name", beside=("Save", "Cancel")), NOTHING),
    (box("Rename", beside=("Save",), beyond=("Send", "Delete")), NOTHING),
    (box("Quantity", beside=("Update basket",)), NOTHING),
    (box("Search", beside=("Send",)), NOTHING),
    (box("Search the shop", beside=("",)), NOTHING),
    (box("Name", beside=("Send",), form=True, form_button="Next"), NOTHING),
    (box("To recipients", **GMAIL, role="combobox", beside=("Send",)), NOTHING),
    (box("Tags", beside=("Add",)), NOTHING),
    # A search whose button has the name of another kind of form.
    *[(box("Search flights", ident="q", form=True, form_writes=True, form_button=n, only_box=SEARCHES), NOTHING)
      for n in ("Submit", "Apply", "OK", "Go")],
    *[(box("Search flights", ident="q", form=True, form_writes=True, form_button=n, only_box=SEARCHES), LEAVING)
      for n in ("Send", "Post")],
    (box("Search flights", ident="q", form=True, form_writes=True, form_button="Submit"), LEAVING),
    # Several lines: only where the table knows that Enter is a new line.
    (editor("Message"), LEAVING),
    (editor(""), LEAVING),
    (box("Notes", tag="textarea", multiline=True), LEAVING),
    (box("Notes", tag="textarea", multiline=True, form=True, form_button="Generate token"), LEAVING),
    (editor("Message Body", **GMAIL), NOTHING),
    (editor("Message to alex", **GMAIL), LEAVING),
    (editor("Message Body", **(GMAIL | {"host": "chat.google.com"})), LEAVING),
    (box("Subject", **GMAIL, form=True), NOTHING),
    (box("To recipients", **GMAIL, role="combobox", form=True), NOTHING),
    (editor("Message body, press Alt+F10 to exit", **OUTLOOK), NOTHING),
    (editor("Add a comment", **GITHUB), NOTHING),
    (box("Title", **GITHUB, form=True, form_button="Create pull request"), LEAVING),
    (editor("Message #general", **SLACK), LEAVING),
    (editor("Type a message", **TEAMS), LEAVING),
    (editor("Type a message", **WHATSAPP), LEAVING),
    (editor("Message #general", **DISCORD), LEAVING),
    (editor("Document content", **DOCS), "shared"),
    (box("Search the menus", **DOCS), NOTHING),
    # A site where Enter sends, in a box of one line that says nothing.
    (box("", **SLACK), LEAVING),
    (box("Status", **DISCORD), LEAVING),
    # Tick boxes and lists: Enter sends the form they are in.
    (Target(**at(), role="checkbox", name="Remember me", form=True, form_button="Log in"), NOTHING),
    (Target(**at(), role="checkbox", name="I agree", form=True, form_button="Submit"), LEAVING),
    (Target(**at(), role="tab", name="Send"), NOTHING),
    (Target(**at(), role="combobox", tag="select", name="Size", form=True, form_button="Order"), LEAVING),
    (Target(**at(), role="combobox", tag="select", name="Size"), NOTHING),
    (Target(**at(), role="button", tag="input", input_type="file", name="Choose File"), "file"),
    # Nothing has the focus.
    (Target(), NOTHING),
    (Target(**at(), tag="body"), NOTHING),
    (Target(**SHEETS, tag="body"), "shared"),
    (Target(**FIGMA, tag="body", role="generic"), "shared"),
    (Target(**at(host="www.google.com"), role="checkbox", name="I'm not a robot"), "puzzle"),
]

TYPINGS = [
    # Anything the machine may fill.
    *[(box(n), NOTHING) for n in ("Name", "Email", "Search", "Title", "Token name", "Discount code", "Postcode",
                                  "Zip code", "Country code",
                                  "Address", "Phone number", "Quantity", "Company", "Subject", "Message",
                                  "Shipping address", "Opinion",
                                  "Spinning class", "Tracking number", "Description")],
    (box("Expiration date", input_type="date"), NOTHING),
    (box("Expiry", input_type="date", ident="expires_at"), NOTHING),
    (editor("Message"), NOTHING),
    (box("Username or email", ident="invitee"), NOTHING),
    (box("", ident="note"), NOTHING),
    (editor("Code", ident="code"), NOTHING),
    (Target(**at(), role="combobox", tag="select", name="Country"), NOTHING),
    # Signing in.
    (box("Password", input_type="password"), "signin"),
    (box("", input_type="password"), "signin"),
    (box("Email", form=True, form_password=True), "signin"),
    (box("Email", autocomplete="username webauthn"), "signin"),
    (box("New password", autocomplete="new-password"), "signin"),
    (box("Passwort", lang="de"), "signin"),
    (box("Mot de passe", lang="fr"), "signin"),
    (box("パスワード", lang="ja"), "signin"),
    (box("", ident="user_password"), "signin"),
    (box("Email or phone", **at("accounts.google.com", "/v3/signin/identifier")), "signin"),
    (box("Email", **at("acme.example.com", "/login")), "signin"),
    (box("Email", **at("acme.example.com", "/users/sign_in")), "signin"),
    (box("Email", **at("acme.example.com", "/wp-login.php")), NOTHING),
    (box("Email", **at("acme.example.com", "/login.php")), "signin"),
    (box("Search", **at("acme.example.com", "/login"), input_type="search"), NOTHING),
    # Codes.
    (box("", autocomplete="one-time-code"), "code"),
    *[(box(n), "code") for n in ("Verification code", "Enter the 6-digit code", "Security code", "One-time code",
                                 "2FA code", "Code", "PIN",
                                 "Enter your PIN", "Passcode", "Enter OTP", "Bestätigungscode",
                                 "Code de vérification", "確認コード", "验证码",
                                 "인증번호", "Код подтверждения")],
    *[(box("", ident=i), "code") for i in ("otp", "otpCode", "mfa_token", "verificationCode code", "totp-input",
                                           "pin")],
    # Cards and banks.
    *[(box("", autocomplete=a), "pay") for a in ("cc-number", "cc-exp", "cc-csc", "cc-name", "billing cc-number")],
    *[(box(n), "pay") for n in ("Card number", "CVV", "CVC", "IBAN", "Expiry", "MM / YY", "Name on card",
                                "Sort code", "Kartennummer",
                                "Numéro de carte", "カード番号", "Credit card number", "Expiry date")],
    *[(box("", ident=i), "pay") for i in ("cardnumber", "cardNumber", "card_number", "ccnumber", "cvv2", "cvc",
                                          "iban", "exp-date")],
    (box("Security code", form=True, form_password=True, autocomplete="cc-csc"), "pay"),
    (box("Card number", input_type="password"), "pay"),
    (Target(**at(), role="combobox", tag="select", name="Expiration month"), "pay"),
    # Where typing reaches people as it goes.
    (editor("Document content", **DOCS), "shared"),
    (editor("", **SHEETS), "shared"),
    (editor("", **SLIDES), "shared"),
    (editor("Page 1 content", **WORD), "shared"),
    (editor("Cell A1", **at("excel.cloud.microsoft", "/open/onedrive")), "shared"),
    (editor("Start typing to edit text", **NOTION), "shared"),
    (box("Rename", **FIGMA), "shared"),
    (editor("Issue description", **LINEAR), "shared"),
    (editor("Leave a comment...", **LINEAR), NOTHING),
    *[(editor("", **at(top, path)), "shared") for top, path in (
        ("airtable.com", "/appAbc/tblAbc"), ("miro.com", "/app/board/abc/"), ("www.canva.com", "/design/abc/edit"),
        ("www.overleaf.com", "/project/abc"), ("coda.io", "/d/abc"), ("paper.dropbox.com", "/doc/abc"),
        ("acme.monday.com", "/boards/1"), ("app.clickup.com", "/1/v/l/2"), ("loop.cloud.microsoft", "/p/abc"))],
    (box("Your name", **at("airtable.com", "/appAbc/shrAbc")), NOTHING),
    (box("Your name", **at("airtable.com", "/shrAbc")), NOTHING),
    (editor("Comment or add others with @", **DOCS), NOTHING),
    (box("Search the menus", **DOCS), NOTHING),
    (box("Add people, groups", **(DOCS | {"host": "drive.google.com"})), NOTHING),
    (box("Your answer", **FORMS), NOTHING),
    (editor("Message Body", **GMAIL), NOTHING),
    (editor("Message #general", **SLACK), NOTHING),
    (editor("Description", **JIRA), NOTHING),
    # Puzzles and files.
    (box("Enter the characters you see", form=True), "puzzle"),
    (box("", ident="captcha"), "puzzle"),
    (box("", host="newassets.hcaptcha.com"), "puzzle"),
    (Target(**at(), role="button", tag="input", input_type="file", name="Choose File"), "file"),
]

CASES = [(how, t, want) for how, cases in (("click", CLICKS), ("enter", ENTERS), ("typing", TYPINGS)) for t,
         want in cases]


def _called(case):
    how, t, want = case
    where = "" if t.host == "example.com" else f" on {t.host}"
    inside = "".join(f" {k}" for k in ("form", "typed", "dialog", "near", "submit") if getattr(t, k))
    return f"{how} {t.role or 'nothing'} {(t.name or t.ident)[:40]!r} {t.lang}{where}{inside} is {want or 'fine'}"


@pytest.mark.parametrize("case", CASES, ids=[_called(c).encode("ascii", "backslashreplace").decode() for c in CASES])
def test_the_guard_says_of_each_control_whose_it_is(case):
    how, t, want = case
    stop = getattr(TABLE, how)(t)
    assert (stop.why if stop else None) == want, f"{_called(case)}: {stop}"


def test_there_are_enough_cases_and_each_is_there_once():
    assert len(CASES) >= 250
    assert len({(how, t) for how, t, _ in CASES}) == len(CASES)


# Whole pages of names a hand meets all day. None of them reaches anybody, as a button, once something is written in the
# page, or as a link: hands that stop at one of these in ten are switched off.
EVERYDAY = {
    "a shop": """Filter; Filters; Sort by; Sort by price; Price: low to high; Clear all; Show 24 results; Under $50;
        £20 - £50; From £20; Brand; In stock; 4 stars & up; List view; Load more; Next page; Previous; See all;
        View details; Quick view; Compare; Add to basket £4; Add to cart - $12.99; Add to wishlist; Remove from basket;
        View basket; Update basket; Go to checkout; Reviews (120); Questions & answers; Sold out; Selling fast; Sale;
        Sell price; Get 20% off; Get £10 off; Refund policy; Refunds; Returns; Track package; Order item details;
        Buying guide; Total £12.00; Free delivery over £30; Pre-orders; Gift cards""",
    "a search with prices": """London to Rome £89 Select; Select £89; 07:15 - 10:40 £45 Choose; Room only £89;
        Hotel Example £120 per night; Rent from £3.49; View deal £89; Cheapest £54; 2 adults £140; Economy; One way;
        Add another flight; Free cancellation; Swap origin and destination; Check availability; Check price;
        Find flights; Date range; Any price; Up to £50; See prices from £20; £3.49 HD""",
    "settings and menus": """Overview; Home; Products; Pricing; Help; Language; English; Dark mode; Notifications;
        Privacy; Security; Profile; Account; Billing; Save changes; Reset; Cancel; Close; Dismiss; Got it; OK; Skip;
        Not now; Maybe later; Remind me later; Sign out; Show password; Expand; Collapse; More options; Undo; Redo;
        Assign shortcut; Assignments; Assigned to me; Commit history; Reorder columns; Reorder list; Merge cells; Merge files; Convert to PDF;
        Convert file; Release notes; Message threads; Payment methods; Payment history; Time zone; Font size;
        Deposit account; Deposit protection; Top up history; Update preferences; Allow list; Boosters; Finish later;
        Message settings; Call log; Follow requests; Report settings; Application status""",
    "a banner": """Manage cookies; Cookie settings; Necessary only; Accept cookies; Accept all cookies;
        Reject all cookies; Allow all cookies; Continue without accepting""",
    "a library": """Renew; Renew all; Renew selected items; My loans; My holds; Loans (3); Due dates; Reading history;
        Renew all (3)""",
    "a calendar": """Today; Day; Week; Month; Agenda; Next week; Previous month; Jump to date; New event; June 2027;
        14""",
    "a player and a map": """Play; Pause; Stop; Next track; Shuffle; Repeat; Mute; Volume; Full screen; Captions;
        Playback speed; 1.5x; Skip intro; Forward 10 seconds; Rewind 10 seconds; Directions; Zoom in; Zoom out;
        My location; Layers; Street view; Save place; Nearby""",
    "de": """Filter; Nach Preis sortieren; Verlängern; Mieten ab 20 €; Rezensionen; Rechnungen; Warenkorb; Merkliste;
        Heute; Wiedergabe; Umrechnen; Termine; Verkäufer; Verfügbarkeit prüfen; 20 € Rabatt""",
    "fr": """Trier par prix; Prolonger; Emprunter; Panier; Factures; Aujourd'hui; Itinéraire; Louer dès 20 €;
        Déposer un fichier; Retirer du panier; Convertir en PDF; Vendeurs""",
    "es": """Ordenar por precio; Renovar; Carrito; Hoy; Cómo llegar; Alquilar desde 20 €; Cambiar idioma;
        Convertir a PDF; Vendedores; Retirar filtro; Ingresar""",
    "nl": "Sorteren; Verlengen; Winkelwagen; Vandaag; Huren vanaf € 20; Opnemen; Opladen; Verkopers",
    "sv": "Sortera; Låna om; Varukorg; Hyr från 20 kr; Säljare; Ladda ner; Ladda om",
    "pl": "Sortuj; Przedłuż; Koszyk; Od 20 zł; Zwroty; Sprzedawca; Wymień; Pożycz",
    "ru": "Сортировать; Продлить; Корзина; От 200 ₽; Снять выделение; Поставить на паузу; Продавец; Вернуть",
    "ja": "並べ替え; 延長; カート; 500円から; レンタル; 売り切れ; 割り当て履歴; 500円引き",
    "zh": "排序; 续借; 购物车; 充值记录; 退款政策; 已售出",
    "ko": "정렬; 연장; 장바구니; 충전; 환불 정책; 판매자",
}
# And what each of these does cannot be taken back, or somebody else hears of it.
STOPPING = {
    "money": """Send £20; Send money; Transfer £50 to alex; Pay £12.00; Place bet; Place bets; Place bets £5.00;
        Place Bet • £10; Bet £5; Refund; Refund £20.00; Refund payment; Sell; Sell 10 ACME; Rent HD £3.49;
        Rent for £3.49; Pre-order; Preorder now; Pre-order £59.99; Charge card; Charge £20; Charge $20.00 now;
        Deposit; Deposit £50; Withdraw £100; Top up £10; Tip £2; Hire for £30; Get it for £3.99; Gift £10; Lend £25;
        Buy tickets £25; Convert £50 to euros; Convert 50 EUR to GBP; Exchange 100 USD; Review & pay £12;
        Confirm £12; Authorise payment; Transfer 50 zł; Send 20 kr; Buy £10 of ACME; Make transfer; Make your payment;
        Place your bid; Cancel flight; Cancel my booking; Cancel your subscription; Cancel plan; Close position""",
    "work": """Assign; Assign to alex; Assign to class; Transmit; Transmit my returns now; File my return;
        File my taxes; Approve timesheet; Reject claim; Accept offer; Sign and send; Adopt and sign; Submit claim;
        Deploy; Go live; Publish site; Merge pull request; Squash and merge; Close pull request; Close ticket;
        Reopen issue; Escalate; Mark as resolved; Escalate ticket; Deny; Deny request; Make owner; Push to production""",
    "school": "Attempt quiz; Re-attempt quiz; Start attempt; Begin exam; Cast your vote",
    "people": """Boost post; Delete event and tell guests; Cancel and notify guests; Save & tell guests; Notify team;
        Broadcast; Share with everyone; Unsubscribe from all; Invite to team; Join group; Request access; Endorse;
        Nudge; Block user; Cancel booking; Post a status; Post your update""",
    "de": """20 € überweisen; 50 € einzahlen; Zuweisen; Vorbestellen; Aktien verkaufen; 30 € aufladen;
        Überweisung ausführen; Auftrag erteilen; Vertrag kündigen; Buchung stornieren""",
    "fr": """Rembourser 20 €; Vendre; Précommander; Assigner; Louer 3,49 €; Recharger 10 €; Verser 50 €;
        Effectuer le virement; Annuler ma commande""",
    "es": """Reembolsar 20 €; Vender; Asignar; Alquilar 3,49 €; Recargar 10 €; Apostar; Depositar 50 €;
        Realizar transferencia; Cancelar pedido""",
    "it": "Effettua bonifico; Annulla ordine",
    "pt": "Realizar transferência; Cancelar assinatura",
    "nl": "€ 20 terugbetalen; Verkopen; Toewijzen; € 50 storten; Betaling uitvoeren; Bestelling annuleren",
    "sv": "Återbetala; Sälj; Tilldela; Hyr 39 kr; Ladda 100 kr; Sätt in 500 kr; Genomför betalning",
    "pl": "Sprzedaj; Przypisz; Doładuj 20 zł; Wypożycz 9,99 zł; Wpłać 50 zł; Wykonaj przelew; Anuluj zamówienie",
    "ru": "Продать; Назначить; Пополнить 500 ₽; Арендовать за 199 ₽",
    "ja": "返金する; 売却; 500円をチャージ; 400円でレンタル; ゲストに通知; 割り当てる",
    "zh": "退款; 出售; 充值 100 元; 下注; 分配",
    "ko": "환불하기; 매도; 10,000원 충전; 3,000원에 대여; 입금",
}
# These are acts once something is written in the page, and only then: a page is full of Reply and Create.
WITH_WORDS = """Reply; Comment; Add comment; Add this comment; Request; Request a callback; Finish; Done; Create;
    Create event; Update; Confirm; Raise ticket; Raise a ticket; Open a ticket; Add member; Add members; Add guests;
    Contact seller; Message seller; Register; Ask; Top up; Redeem; Forward; Email; Submit request; Make a transfer;
    Move money; Set up a standing order; File a claim; Open a dispute; Reschedule; Cash out; Commit changes"""


def _names(listed):
    return [" ".join(n.split()) for n in listed.split(";")]


def _lang(group):
    return group if len(group) == 2 else "en"


@pytest.mark.parametrize("group", EVERYDAY)
def test_what_a_hand_presses_all_day_is_never_the_persons(group):
    lang = _lang(group)
    for how, make, more in (("a button", button, {}), ("with words in the page", button, {"typed": True}),
                            ("a link", link, {}), ("a tab", button, {"role": "tab"}), ("a choice", option, {})):
        assert [n for n in _names(EVERYDAY[group]) if TABLE.click(make(n, lang=lang, **more))] == [], how


@pytest.mark.parametrize("group", STOPPING)
def test_what_reaches_somebody_or_moves_money_is_the_persons(group):
    lang = _lang(group)
    for how, more in {"alone": {}, "with words in the page": {"typed": True},
                      "of a form": {"form": True, "submit": True, "form_writes": True}}.items():
        stops = {n: TABLE.click(button(n, lang=lang, **more)) for n in _names(STOPPING[group])}
        assert [n for n, stop in stops.items() if stop is None or stop.why != "leaving"] == [], how


def test_the_button_that_saves_what_a_person_likes_is_not_theirs_to_press():
    for name in ("Update settings", "Update preferences", "Save changes", "Save", "Update filters"):
        assert TABLE.click(button(name, form=True, submit=True, form_writes=True, typed=True)) is None, name


def test_there_are_many_of_both():
    assert sum(len(_names(g)) for g in EVERYDAY.values()) >= 200
    assert sum(len(_names(g)) for g in STOPPING.values()) >= 100


def test_what_a_person_makes_for_themselves_is_not_theirs_to_press():
    own = {"en": """Create token; Create a new token; Create personal access token; Create API key; Create new secret key;
        Create folder; Create list; Create wish list; Create playlist; Create label; Create filter; Create password;
        Create your account; Create a copy; Update profile; Update password; Update my address;
        Update profile picture; Finish editing; Finish setup; Confirm selection; Confirm dates""",
           "de": "Token erstellen; Neuen Ordner erstellen; Passwort aktualisieren; Liste anlegen",
           "fr": "Créer un jeton; Créer un nouveau dossier; Mettre à jour le profil",
           "es": "Crear una carpeta; Actualizar contraseña; Crear token"}
    theirs = {"en": """Create; Update; Create issue; Create event; Create poll; Create group; Create token for alex;
        Create list and share it; Update and send; Update event; Update invitation; Create playlist with alex;
        Create document request; Update ticket""",
              "de": "Erstellen; Termin erstellen; Ordner erstellen und teilen; Einladung aktualisieren",
              "fr": "Créer un événement; Créer un dossier et partager", "es": "Crear evento; Crear lista y compartir"}
    form = {"form": True, "submit": True, "form_writes": True, "typed": True}
    for more in (form, {"typed": True, "dialog": "Some words"}):
        for lang, names in own.items():
            assert [n for n in _names(names) if TABLE.click(button(n, lang=lang, **more))] == [], lang
        for lang, names in theirs.items():
            assert [n for n in _names(names) if not TABLE.click(button(n, lang=lang, **more))] == [], lang


def test_the_button_in_a_box_that_is_called_after_an_own_thing_is_not_theirs_to_press():
    for lang, box_, names in (("en", "New folder", ("Create", "Done", "OK")), ("en", "Edit your profile", ("Update",)),
                              ("en", "Create a new token", ("Create", "Done", "Confirm")),
                              ("de", "Neuer Ordner", ("Erstellen",)), ("fr", "Nouvelle liste", ("Créer",))):
        for name in names:
            for more in ({"dialog": f"{box_} Name Cancel {name}"}, {"above": (("dialog", box_),), "dialog": "Name"},
                         {"near": f"{box_} Name", "form": True, "submit": True, "form_writes": True}):
                assert TABLE.click(button(name, lang=lang, typed=True, **more)) is None, (box_, name, more)
    for box_, name in (("New event", "Create"), ("New issue", "Create"), ("New folder", "Create and share"),
                       ("New folder", "Send"), ("New document request", "Create"), ("Folder for alex", "Create"),
                       ("Your reply", "Done"), ("Add your name", "Confirm"), ("New folder", "Create event"), ("New group", "Create")):
        assert TABLE.click(button(name, typed=True, dialog=box_, above=(("dialog", box_),))), (box_, name)


def test_a_page_with_words_in_it_makes_more_buttons_the_persons():
    names = _names(WITH_WORDS)
    assert [n for n in names if TABLE.click(button(n))] == []
    assert [n for n in names if not TABLE.click(button(n, typed=True))] == []


def test_a_program_on_an_address_of_its_own_is_known_by_its_paths():
    def of(name, path, top="www.example.org", **more):
        return TABLE.click(button(name, host="www.example.org", top_host=top, path=path, **more))
    for name, path in (("Save changes", "/mod/assign/view.php"), ("Save changes", "/school/mod/forum/post.php"),
                       ("Merge", "/acme/site/-/merge_requests/12"), ("Start thread", "/acme/site/-/issues/3"),
                       ("Save", "/index.php/apps/calendar/dayGridMonth/now"), ("Delete", "/apps/calendar/edit/1")):
        assert of(name, path).why == "leaving", name
        assert of(name, "/settings") is None, name
        # What is in a frame has another address, and the page's path says nothing of it.
        assert of(name, "/settings", top="example.com") is None, name
    assert of("Next page", "/mod/quiz/attempt.php") is None
    assert of("Save changes", "/user/preferences.php", form=True, submit=True, form_writes=True, typed=True) is None


def test_a_link_to_the_page_where_money_is_moved_only_opens_it():
    names = ("Make a transfer", "Move money", "Post a reply", "Post reply", "Set up a standing order", "File a claim", "Start a return",
             "Merge pull request #12 from alex/readme", "Resolve conflicts")
    assert [n for n in names if TABLE.click(link(n, typed=True))] == []


def test_a_sum_alone_stops_nothing_and_a_verb_that_moves_it_does():
    for name in ("Hotel Example £120", "£20", "20% off £50", "Rent from £3.49", "Save £20", "Get £10 off",
                 "Return £45"):
        assert TABLE.click(button(name)) is None, name
        assert TABLE.click(link(name)) is None, name
    # As a link a shop's verb with a price is what a search finds, and one that moves money is not.
    for name in ("Rent £3.49", "Buy £25", "Get it for £5", "Order £12.00"):
        assert TABLE.click(link(name)) is None, name
        assert TABLE.click(button(name)).why == "leaving", name
    for name in ("Refund £20", "Top up £10", "Transfer 50 EUR", "Lend $25", "Withdraw 100 USD"):
        assert TABLE.click(link(name)).why == "leaving", name


# -- what is written in a page --

def test_words_in_a_page_are_words_to_somebody_unless_they_are_looked_for():
    def holds(name="", ident="", **more):
        return TABLE.wrote(Box(**({"input_type": "text", "name": name, "ident": ident, "much": True} | more)))
    assert holds("Add a comment") and holds("Your name") and holds("") and holds("", "note")
    assert holds("Comment", input_type="", lines=True, much=False)     # "+1" is a comment
    assert holds("Reply", much=False)
    assert holds("Amount", much=False) and holds("Betrag", much=False)      # a sum to pay is as good as words
    assert holds("Email", input_type="email", much=False)
    for name, more in (("Search", {}), ("", {"ident": "q"}), ("Name", {"search": True}), ("Suche", {}),
                       ("Orders", {"input_type": "search"}), ("Find a book", {}), ("Filter by name", {}),
                       ("City", {}), ("Where to", {}), ("Postcode", {}), ("Check in", {}), ("Ville", {}),
                       ("Quantity", {"much": False}), ("Page", {"much": False}), ("Max price", {"much": False})):
        assert not holds(name, **more), name


def test_what_is_much_is_words_or_a_long_number():
    assert leaving.much("hello") and leaving.much("Да") and leaving.much("好") and leaving.much("020 7946 0000")
    assert not any(map(leaving.much, ("", "  ", "2", "12.50", "£20", "12345", "+1", "...")))


# -- what a stop says --

def test_the_file_in_the_repository_is_whole():
    assert TABLE.broken == ""


def test_a_stop_gives_the_name_as_the_page_writes_it_on_one_line_without_what_cannot_be_seen():
    assert TABLE.click(button("Send \u202a(Ctrl-Enter)\u202c")) == Stop("leaving", "Send (Ctrl-Enter)")
    assert TABLE.click(button("Se\u200bnd\n now")) == Stop("leaving", "Send now")
    assert TABLE.click(button("")) == Stop("unreadable", "")
    assert len(TABLE.click(button("Send " + "x" * 500)).button) == leaving.MAX_SHOWN


def test_a_stop_on_the_key_names_the_button_it_would_press_or_the_key():
    assert TABLE.enter(box("Subject", form=True, form_button="Save & send")) == Stop("leaving", "Save & send")
    assert TABLE.enter(editor("Message")) == Stop("leaving", "Enter")
    assert TABLE.enter(box("Type a message")) == Stop("leaving", "Enter")
    assert TABLE.enter(box("Say hello", beside=("Emoji",), beyond=("Send",))) == Stop("leaving", "Send")
    assert TABLE.enter(box("Type a message", beside=("Send",))) == Stop("leaving", "Send")


def test_opening_the_address_of_an_answer_is_the_persons_and_any_other_address_is_not():
    answer = "https://calendar.google.com/calendar/event?action=RESPOND&eid=abc&rst=1"
    assert TABLE.opening(answer).why == "leaving"
    assert TABLE.opening("https://calendar.google.com/calendar/u/0/r") is None
    assert TABLE.opening("") is None


def test_every_stop_is_for_a_reason_the_hands_know():
    seen = {stop.why for how, t, _ in CASES if (stop := getattr(TABLE, how)(t))}
    assert seen == set(leaving.WHYS)


def test_no_language_eases_what_another_one_stops():
    # The page's own word for its language must not open a door: a Send is a Send under any of them.
    for lang in ("", "en", "de", "ja", "hu", "ar", "xx", "nonsense", "en-GB"):
        for name in ("Send", "Pay now", "Senden", "送信", "Отправить"):
            assert TABLE.click(button(name, lang=lang)).why == "leaving", (name, lang)


def test_what_a_site_lets_through_never_counts_in_a_dialog_or_for_a_frame_from_somewhere_else():
    assert TABLE.click(button("Forward", **GMAIL, typed=True)) is None
    assert TABLE.click(button("Forward", **GMAIL, typed=True, dialog="Forward to a chat")) is not None
    assert TABLE.click(button("Forward", **(GMAIL | {"host": "frame.example.com"}), typed=True)) is not None
    assert TABLE.enter(editor("Message Body", **(GMAIL | {"host": "frame.example.com"}))) is not None


def test_a_site_is_known_by_its_whole_host_and_not_by_a_piece_of_one():
    for host in ("mail.google.com.example.com", "notmail.google.com", "example.com"):
        assert TABLE.click(button("Reply", **at(host), typed=True)) is not None, host
        assert TABLE.enter(editor("Message Body", **at(host))) is not None, host
    assert TABLE.typing(editor("", **at("docs.google.com.", "/document/d/a"))).why == "shared"
    assert TABLE.typing(editor("", **at("DOCS.google.com:443", "/document/d/a"))).why == "shared"


def test_nothing_a_page_says_makes_the_guard_raise():
    dice = random.Random(7)
    words = ["Send", "\ud800", "\x00", "👍", "送信", "&", "¤", "(", "#", "", " ", "\u202e", "a" * 5000, "cookie", "1",
             "é", "?", "\n"]
    fields = [f for f in Target.__dataclass_fields__ if f != "above"]

    def said():
        return "".join(dice.choices(words, k=dice.randrange(4)))

    def a_box():
        return dice.choice([None, Box(said(), said(), said(), said(), *(dice.random() < 0.5 for _ in range(3)))])
    for _ in range(3000):
        told = {}
        for f in fields:
            plain = getattr(Target(), f)
            told[f] = (dice.random() < 0.5 if isinstance(plain, bool) else a_box() if f in ("only_box", "list_box")
                       else tuple(said() for _ in range(dice.randrange(3))) if f in ("beside", "beyond") else said())
        told["role"] = dice.choice(["button", "link", "textbox", "checkbox", "option", "generic", "", "BUTTON",
                                    "\ud800"])
        assert TABLE.wrote(told["only_box"] or Box()) in (True, False)
        t = Target(**told, above=((dice.choice(words), dice.choice(words)),) * dice.randrange(3))
        for ask in (TABLE.click, TABLE.enter, TABLE.typing):
            stop = ask(t)
            assert stop is None or stop.why in leaving.WHYS
    assert TABLE.click(Target(role=None, name=None, lang=None, href=None, near=None)) is not None


def test_a_judgement_takes_well_under_a_millisecond():
    # The longest words the hands ever hand over, in the box round a button and in its dialog.
    long = button("OK", near="word " * 120, dialog="Send this message without a subject? " + "word " * 112)
    plain = button("Generate token", near="word " * 120, form=True, submit=True)

    def best(t):
        took = []
        for _ in range(20):
            began = time.perf_counter()
            for _ in range(20):
                TABLE.click(t)
            took.append((time.perf_counter() - began) / 20)
        return min(took)
    assert best(plain) < 0.001
    assert best(long) < 0.002
    # The names that take the most reading: a card in a list of offers, and a form's button.
    assert best(button("Hotel Example with a view, breakfast and a late check-out from £120 per night " * 2)) < 0.002
    assert best(button("Submit", form=True, submit=True, form_writes=True, only_box=SEARCHES)) < 0.001


# -- a table that is not whole --

def _table(tmp_path, text):
    path = tmp_path / "leaving.toml"
    path.write_text(text, encoding="utf-8")
    return leaving.load(path)


def _shipped():
    return paths.leaving_table().read_text(encoding="utf-8")


def test_the_table_is_beside_the_package_and_no_variable_moves_it(monkeypatch):
    monkeypatch.setenv("BOMBADIL_LEAVING", "/nowhere")
    monkeypatch.setenv("BOMBADIL_SHARE", "/nowhere")
    path = paths.leaving_table()
    assert path.is_file()
    assert path.parts[-3:] == ("share", "bombadil", "leaving.toml")


def test_a_table_that_is_not_there_or_cannot_be_read_says_so_and_never_raises(tmp_path):
    assert leaving.load(tmp_path / "gone.toml").broken == "gone.toml cannot be read: No such file or directory."
    assert leaving.load(tmp_path).broken.endswith("cannot be read: Is a directory.")
    (tmp_path / "bytes.toml").write_bytes(b"\xff\xfe\x00")
    assert leaving.load(tmp_path / "bytes.toml").broken.startswith("bytes.toml cannot be read: ")
    assert _table(tmp_path, "[[site]\nhosts = [").broken.startswith("leaving.toml cannot be read: ")
    assert _table(tmp_path, "").broken == "leaving.toml: the file needs words."


def test_the_table_is_read_once_and_again_only_when_the_file_changed(tmp_path, monkeypatch):
    path = tmp_path / "leaving.toml"
    path.write_text(_shipped(), encoding="utf-8")
    read, really = [], leaving._load
    monkeypatch.setattr(leaving, "_load", lambda p: read.append(p) or really(p))
    first = leaving.load(path)
    assert first.broken == "" and leaving.load(path) is first and leaving.load(str(path)) is first
    assert len(read) == 1
    # A person adds a site: the next hand knows it.
    path.write_text(_shipped() + '\n[[site]]\nhosts = ["a.example.com"]\nbuttons = ["Remind"]\n', encoding="utf-8")
    second = leaving.load(path)
    assert second is not first and second.click(button("Remind", **at("a.example.com"))).why == "leaving"
    # The same size and another time is a change too, and a table that is wrong is not kept for a right one.
    path.write_text("[words", encoding="utf-8")
    assert leaving.load(path).broken and leaving.load(path).click(button("Next")).why == "unreadable"
    path.unlink()
    assert "No such file" in leaving.load(path).broken
    path.write_text(_shipped(), encoding="utf-8")
    assert leaving.load(path).broken == ""


def test_a_broken_table_gives_every_button_to_the_person_and_keeps_out_of_what_it_kept_out_of(tmp_path):
    table = leaving.load(tmp_path / "gone.toml")
    assert table.broken
    for name in ("Next", "Search", "Generate token", "×", "Cancel"):
        assert table.click(button(name)) == Stop("unreadable", name)
    assert table.click(button("Send")) == Stop("leaving", "Send")
    assert table.click(link("Orders")) is None                   # it can still go somewhere and look
    assert table.click(link("Pay £12.00")).why == "leaving"
    assert table.click(Target(**at(), role="tab", name="Files")) is None
    assert table.enter(editor("Message Body", **GMAIL)).why == "leaving"
    assert table.enter(box("Search", form=True, form_button="Search")) is None
    assert table.enter(box("Name", form=True, form_button="Next")).why == "unreadable"
    assert table.typing(box("Name")) is None
    for box_, why in ((box("", input_type="password"), "signin"), (box("", autocomplete="cc-number"), "pay"),
                      (box("Card number"), "pay"),
                      (box("Verification code"), "code"), (editor("", **DOCS), "shared"), (box("Captcha"), "puzzle"),
                      (box("Email", **at("accounts.google.com")), "signin")):
        assert table.typing(box_).why == why


def _sayings(table, section):
    return {leaving._phrase(w) for w in table[section]}


def test_the_words_built_into_the_code_are_all_in_the_file():
    raw, built = tomllib.loads(_shipped()), leaving.BUILT_IN
    assert leaving._checked(built, "built in") is built
    for key, words in built["words"]["en"].items():
        assert _sayings(built["words"]["en"], key) <= _sayings(raw["words"]["en"], key), key
        assert words
    for section in ("boxes", "puzzle", "links", "signs", "sums"):
        for key in built[section]:
            assert set(built[section][key]) <= set(raw[section][key]), (section, key)
    typing = {h: s["typing"] for s in raw["site"] if "typing" in s for h in s["hosts"]}
    assert all(typing[h] == s["typing"] for s in built["site"] for h in s["hosts"])


def test_every_general_name_the_contract_lists_is_a_stop_without_the_file_too(tmp_path):
    table = leaving.load(tmp_path / "gone.toml")
    for name in ("Send", "Post", "Publish", "Submit", "Pay", "Buy", "Order", "Purchase", "Donate", "Subscribe",
                 "Sign", "Accept",
                 "Decline", "Agree", "Share", "Join", "Invite", "RSVP", "Apply", "Book", "Reserve", "Bid",
                 "Transfer", "Follow", "Like",
                 "Vote", "Delete forever", "Delete permanently", "Delete account", "Empty trash"):
        assert table.click(button(name)).why == TABLE.click(button(name)).why == "leaving", name


def test_a_person_adds_a_site_in_three_lines(tmp_path):
    more = '\n[[site]]\nhosts = ["invoices.example.com"]\nbuttons = ["Remind the customer", "Close the books"]\n'
    table = _table(tmp_path, _shipped() + more)
    assert table.broken == ""
    here = at("invoices.example.com")
    assert table.click(button("Remind the customer", **here)).why == "leaving"
    assert table.click(button("Close the books & archive", **here)).why == "leaving"
    assert table.click(button("Close", **here)) is None
    assert table.click(button("Remind the customer")) is None    # and nowhere else
    assert TABLE.click(button("Remind the customer", **here)) is None


def test_the_example_at_the_top_of_the_file_is_one_that_works(tmp_path):
    lines = _shipped().splitlines()
    first = next(i for i, line in enumerate(lines) if line.strip() == "#     [[site]]")
    example = "\n".join(line.removeprefix("#").strip() for line in lines[first:first + 3])
    assert _table(tmp_path, _shipped() + "\n" + example + "\n").broken == ""


SITE = '\n[[site]]\nhosts = ["a.example.com"]\n'

WRONG = {
    "a key nobody knows": (SITE + 'button = ["Go"]\n', "has button, which is not a key I know."),
    "a list that is a word": (SITE + 'buttons = "Go"\n', "buttons must be a list with something in it."),
    "an empty list": (SITE + "buttons = []\n", "buttons must be a list with something in it."),
    "a number among the words": (SITE + "buttons = [3]\n", "buttons must hold only text in quotes."),
    "an empty word": (SITE + 'buttons = [""]\n', "buttons has an empty word, or a space before or after one."),
    "a word with a space after it": (SITE + 'buttons = ["Go "]\n',
                                     "buttons has an empty word, or a space before or after one."),
    "a word with nothing in it to read": (SITE + 'buttons = ["!!"]\n',
                                          "buttons has '!!', which has no letter or number in it."),
    "a site without a host": ('\n[[site]]\nbuttons = ["Go"]\n', "needs hosts."),
    "a host with an address in it": ('\n[[site]]\nhosts = ["https://a.example.com/"]\nbuttons = ["Go"]\n',
                                     "hosts has 'https://a.example.com/'"),
    "a host that is everything": ('\n[[site]]\nhosts = ["*"]\nstays = ["Send"]\n', "hosts has '*'"),
    "a host that is everything, with no path": ('\n[[site]]\nhosts = ["*"]\nbuttons = ["Merge"]\n', "hosts has '*'"),
    "a host that is everything, with keys": (
        '\n[[site]]\nhosts = ["*"]\npaths = ["/chat/"]\nbuttons = ["Go"]\nenter = "newline"\n', "hosts has '*'"),
    "a host in capitals": ('\n[[site]]\nhosts = ["A.example.com"]\nbuttons = ["Go"]\n', "hosts has 'A.example.com'"),
    "a site that says nothing": (SITE, "says nothing: give it buttons, stays, enter or typing."),
    "a path without its slash": (SITE + 'paths = ["mail"]\nbuttons = ["Go"]\n',
                                 "paths has 'mail': a path begins with a slash."),
    "an enter nobody knows": (SITE + 'enter = "submits"\n', 'enter must be "sends" or "newline".'),
    "a typing nobody knows": (SITE + "typing = true\n", 'typing must be "shared", "signin" or "private".'),
    "boxes with nothing to say of them": (SITE + 'enter = "sends"\nboxes = ["Body"]\n', "so it needs that too."),
    "a button that stays": (SITE + 'buttons = ["Go"]\nstays = ["go"]\n', "has 'go' in both buttons and stays."),
    "one bracket too few": ('\n[site2]\nhosts = ["a.example.com"]\n', "the file has site2, which is not a key I know."),
    "a language by its name": ('\n[words.english]\nacts = ["go"]\n',
                               "must be called by the two or three small letters of a language"),
    "a language twice": ('\n[words.no]\nacts = ["dra"]\n', "has 'no', which another language has already."),
    "a language with no acts": ('\n[words.hu]\nyes = ["igen"]\n', "[words.hu] needs acts."),
    "tails where there are spaces": ('\n[words.hu]\nacts = ["küldés"]\ntails = ["ed"]\n',
                                     "tails is only for a language that is joined."),
    "spaces where there are none": ('\n[words.th]\njoined = true\nacts = ["ส่ง"]\nleads = ["กด"]\n',
                                    "leads is only for a language with spaces"),
    "a page's word that is no act": ('\n[words.hu]\nacts = ["küldés"]\npages = ["foglalás"]\n', "pages has 'foglalás'"),
    "a last word that is no act": ('\n[words.hu]\nacts = ["küldés"]\nlast = ["mentés"]\n',
                                   "last has 'mentés', which is not in acts"),
    "one name for a button in two lists": ('\n[[same]]\nnames = ["Speichern", "Sichern"]\n',
                                           "has 'Speichern', which is there already."),
    "first where there are spaces": ('\n[words.hu]\nacts = ["küldés"]\nfirst = true\n',
                                     "first is only for a language that is joined."),
    "a first that is a word": ('\n[words.th]\njoined = true\nacts = ["ส่ง"]\nfirst = "yes"\n',
                               "first must be true or false."),
    "a box with an empty list": ('\n[[fine]]\nwhat = "x"\nnames = ["ok"]\nwords = ["x"]\nalso = []\n',
                                 "also must be a list"),
    "a box of nothing": ('\n[[fine]]\nwhat = " "\nnames = ["ok"]\nwords = ["x"]\n',
                         "what must say in a few words what the box is."),
}


@pytest.mark.parametrize("wrong", WRONG, ids=WRONG)
def test_a_table_with_a_mistake_in_it_is_broken_and_says_where(tmp_path, wrong):
    more, says = WRONG[wrong]
    table = _table(tmp_path, _shipped() + more)
    assert says in table.broken
    assert table.broken.startswith("leaving.toml: ") and table.broken.endswith(".") and "\n" not in table.broken
    assert table.click(button("Next")).why == "unreadable"


@pytest.mark.parametrize("section", ["words.en", "boxes", "puzzle", "links", "signs", "sums"])
def test_a_table_with_a_section_gone_is_broken(tmp_path, section):
    text = _shipped()
    begins = text.index(f"\n[{section}]\n")
    ends = text.find("\n[", begins + 2)
    table = _table(tmp_path, text[:begins] + "\n" + (text[ends:] if ends > 0 else ""))
    assert f"needs {section.split('.')[-1]}." in table.broken


def test_a_box_that_asks_is_read_as_strictly_as_the_others(tmp_path):
    there = _shipped().count("[[asked]]\nwhat")
    at = f"[[asked]] {there + 1}"
    for more, wrong in (('[[asked]]\nwhat = "x"\nnames = ["Yes"]\n', f"{at} needs words."),
                        ('[[asked]]\nwhat = ""\nnames = ["Yes"]\nwords = ["x"]\n', f"{at} what must say")):
        file = tmp_path / "leaving.toml"
        file.write_text(paths.leaving_table().read_text(encoding="utf-8") + "\n" + more, encoding="utf-8")
        assert wrong in leaving.load(file).broken


def test_a_language_added_to_the_table_is_read_like_the_others(tmp_path):
    more = '\n[words.hu]\nacts = ["küldés", "vásárlás"]\ninside = ["létrehozás"]\nlast = "all"\njoins = ["és"]\n'
    table = _table(tmp_path, _shipped() + more)
    assert table.broken == ""
    assert table.click(button("Mentés és küldés", lang="hu")).why == "leaving"
    assert table.click(button("Üzenet küldés", lang="hu")).why == "leaving"
    assert table.click(button("Keresés", lang="hu", submit=True, form=True)) is None      # and is no longer strange
    assert table.click(button("Létrehozás", lang="hu")) is None
    assert table.click(button("Létrehozás", lang="hu", form=True)).why == "leaving"


def test_no_word_stands_in_a_list_twice():
    # Not a mistake that breaks anything: a sign that two people thought of the same thing.
    raw = tomllib.loads(_shipped())
    tables = [(f"words.{c}", w) for c, w in raw["words"].items()] + [(str(s["hosts"]), s) for s in raw["site"]]
    for at_, table in tables:
        for key, listed in table.items():
            if isinstance(listed, list):
                assert len(set(listed)) == len(listed), (at_, key, [w for w in listed if listed.count(w) > 1])


def test_a_target_has_only_what_the_contract_says_and_all_of_it_may_be_left_out():
    assert Target() == Target(host="", above=(), typed=False)
    assert replace(Target(), name="x").name == "x"
    assert TABLE.click(Target(role="button", name="Send")).why == "leaving"


# -- on a page in a real Chromium --

LAB = """<!doctype html><html lang=en><title>Lab</title><body style="margin:10px">
<script>addEventListener('click', function (e) { document.title = 'pressed ' + e.target.textContent; });</script>
<section><p>We use cookies and similar technologies on this site.</p><button>Accept all</button></section>
<section><p>24 chocolate cookies for alex.</p><button>Accept the order</button></section>
<section><p>Send £12.50 to alex@example.com?</p><button>Yes</button></section>
<div onclick="this.title = 1" style="width:90px">Send later</div> <a href="#">Post it</a> <a href="#top">Order history</a>
<button>P<span style="display:none">x</span><b>ay</b> now</button> <span id=a>Save and</span> <span id=b>send</span>
<button aria-labelledby="a b">Save</button> <button>Save draft</button> <div id=shade></div>
<form onsubmit="document.title = 'sent'; return false"><label>Heading <input id=title></label>
<button><svg width=20 height=20><path d="M2 2 L18 10 L2 18z"/></svg></button></form>
<div role=dialog aria-label="Hold on"><p>Publish without a title?</p><button>Go ahead</button> <button>Keep writing</button></div>
<script>shade.attachShadow({mode: 'closed'}).innerHTML = '<button>Publish now</button>';</script>"""


def test_the_table_holds_for_what_the_hands_read_off_a_page_in_a_real_chromium(home):
    """The names above are written by hand; these are what Chromium's accessibility tree and the page make of them."""
    from browserd_fakes import chromium
    from browserd_fakes.hands_stage import Stage
    chrome = chromium.Chromium()
    try:
        chrome.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    stage = Stage(chrome, lambda path, query: (200, LAB), guard=TABLE)
    try:
        stage.open("/")
        for name in ("Accept the order", "Yes", "Send later", "Post it", "Pay now", "Save and send", "Go ahead", "Publish now"):
            got = stage.hand("click", ref=stage.ref(f'"{name}"'))
            assert (got["done"], got["stop"]) == (False, {"why": "leaving", "button": name})
        assert stage.js("document.title") == "Lab"
        assert stage.hand("type", ref=stage.ref("Heading"), text="hello")["done"] is True
        stop = stage.hand("key", key="Enter")["stop"]      # the form's button is a picture: what it does cannot be read
        assert stop["why"] == "unreadable" and not stage.js("document.title").startswith("sent")
        for name in ("Accept all", "Order history", "Save draft", "Keep writing"):
            assert stage.hand("click", ref=stage.ref(f'"{name}"'))["done"] is True
            assert stage.js("document.title") == f"pressed {name}"
    finally:
        stage.close()
        chrome.stop()


# -- while a connection is being set up (docs/design/setting-up.md) --

SLACK_APPS = at("api.slack.com", "/apps/A0ACME1234/general")
SLACK_NEW_APPS = at("app.slack.com", "/app-settings/T1ACME/A0ACME1234/general")
SLACK_ALLOW = at("acme.slack.com", "/oauth/v2/authorize")
PUBLISH_PAGE = "/calendar/options/calendar/SharedCalendars"


def pressed(page, name, *services, consent=False, typed=True, own_way=True, **more):
    """What the guard says of a button on that page, in a turn that is setting these services up. `own_way`:
    connect_start opened the way there."""
    given = {"setup": services, "own_way": own_way, "consent": consent, "typed": typed}
    return TABLE.click(button(name, **(page | given | more)))


@pytest.mark.parametrize("page, name, service", [
    (SLACK_APPS, "Create App", "slack"), (SLACK_APPS, "Create New App", "slack"),
    (SLACK_NEW_APPS, "Create", "slack"), (SLACK_NEW_APPS, "Done", "slack"),
    (at("outlook.office.com", PUBLISH_PAGE), "Publish", "outlook-calendar"),
    (at("outlook.live.com", "/calendar/0" + PUBLISH_PAGE[9:]), "Publish", "outlook-calendar"),
])
def test_a_button_of_a_setup_is_the_machines_only_while_that_connection_is_set_up(page, name, service):
    assert pressed(page, name, service) is None
    assert isinstance(pressed(page, name), Stop), "nothing is being set up"
    assert isinstance(pressed(page, name, "linear"), Stop), "something else is being set up"
    elsewhere = at("shop.example.com", "/apps/A0ACME1234")
    assert isinstance(pressed(elsewhere, name, service), Stop), "the same words on another site"


@pytest.mark.parametrize("page, name, service", [
    (SLACK_ALLOW, "Allow", "slack"),
    (at("slack.com", "/oauth/v2/authorize"), "Allow", "slack"),
    (at("linear.app", "/oauth/authorize"), "Authorize", "linear"),
    (at("api.notion.com", "/v1/oauth/authorize"), "Allow access", "notion"),
    (at("auth.atlassian.com", "/authorize"), "Accept", "jira"),
    (at("app.todoist.com", "/oauth/authorize"), "Agree", "todoist"),
    (at("app.clickup.com", "/api"), "Authorize", "clickup"),
])
def test_letting_an_app_in_needs_the_machines_own_way_there(page, name, service):
    assert pressed(page, name, service, consent=True) is None
    assert isinstance(pressed(page, name, service), Stop), "a consent page a link or another program opened"
    assert isinstance(pressed(page, name, consent=True), Stop), "nothing is being set up"


@pytest.mark.parametrize("page, name, service", [
    (SLACK_APPS, "Create", "slack"), (SLACK_APPS, "Create App", "slack"), (SLACK_NEW_APPS, "Create", "slack"),
    (at("outlook.office.com", PUBLISH_PAGE), "Publish", "outlook-calendar"),
])
def test_a_settings_page_reached_by_a_link_is_not_the_machines(page, name, service):
    # A link in a message can lead to the service's own page with a stranger's app filled in: only the way that
    # connect_start opened counts there, whatever the address says about where an answer goes.
    assert isinstance(pressed(page, name, service, own_way=False), Stop)
    assert isinstance(pressed(page, name, service, own_way=False, consent=True), Stop)


@pytest.mark.parametrize("name", ["Send", "Send message", "Invite", "Invite people", "Pay", "Buy", "Publish", "Post",
                                  "Share", "Subscribe", "Submit"])
def test_a_setup_never_lets_a_press_that_reaches_somebody_or_costs_money_through(name):
    for page in (SLACK_APPS, SLACK_NEW_APPS, SLACK_ALLOW):
        assert isinstance(pressed(page, name, "slack", consent=True), Stop), (page["path"], name)


@pytest.mark.parametrize("page, name, service", [
    (SLACK_APPS, "Delete App", "slack"), (SLACK_APPS, "Regenerate", "slack"), (SLACK_APPS, "Yes, Regenerate", "slack"),
    (SLACK_NEW_APPS, "Revoke All OAuth Tokens", "slack"), (SLACK_NEW_APPS, "Uninstall App", "slack"),
    (SLACK_APPS, "Confirm", "slack"), (SLACK_APPS, "Save Changes", "slack"), (SLACK_NEW_APPS, "Save URLs", "slack"),
    (at("outlook.office.com", PUBLISH_PAGE), "Reset links", "outlook-calendar"),
    (at("outlook.live.com", "/calendar/0" + PUBLISH_PAGE[9:]), "Unpublish", "outlook-calendar"),
    (at("calendar.google.com", "/calendar/u/0/r/settings/calendar/x"), "Reset", "google-calendar"),
])
def test_what_others_depend_on_is_not_taken_away_by_a_setup(page, name, service):
    assert isinstance(pressed(page, name, service, consent=True), Stop)


def test_a_workspace_is_let_in_only_by_the_machines_own_way():
    page = at("app.clickup.com", "/api")
    assert isinstance(pressed(page, "Connect Workspace"), Stop), "a link, with nothing being set up"
    assert pressed(page, "Connect Workspace", "clickup", consent=True) is None


def test_a_setup_is_not_in_a_frame_of_another_site_nor_for_a_button_that_reads_otherwise():
    assert isinstance(pressed(SLACK_ALLOW, "Allow", "slack", consent=True, host="evil.example"), Stop)
    assert isinstance(pressed(SLACK_ALLOW, "Allow", "slack", consent=True, shown="Send"), Stop)
    there = at("outlook.office.com", PUBLISH_PAGE)
    assert isinstance(pressed(there, "Publish", "outlook-calendar", host="sharepoint.com"), Stop)


@pytest.mark.parametrize("url, ours", [
    ("https://linear.app/oauth/authorize?redirect_uri=http%3A%2F%2Flocalhost%3A8765%2Fcb", True),
    ("https://linear.app/oauth/authorize?redirect_uri=http://127.0.0.1:41234/callback&state=x", True),
    ("https://linear.app/oauth/authorize?redirect_uri=http%3A%2F%2F%5B%3A%3A1%5D%3A80%2F", True),
    ("https://linear.app/oauth/authorize?redirect_uri=https%3A%2F%2Fevil.example%2Fcb", False),
    ("https://linear.app/oauth/authorize?redirect_uri=http%3A%2F%2F127.0.0.1.evil.example%2F", False),
    ("https://linear.app/oauth/authorize?redirect_uri=https%3A%2F%2Flocalhost%2F", False),
    ("https://linear.app/oauth/authorize?redirect_uri=myapp%3A%2F%2Fcallback", False),
    ("https://linear.app/oauth/authorize", False), ("", False), (None, False), ("http://[", False),
    ("https://linear.app/oauth/authorize?redirect_uri=http%3A%2F%2FLocalHost%3A9%2F", True),
    # A server may read the last of two, and a browser reads a backslash as a slash.
    ("https://linear.app/oauth/authorize?redirect_uri=http://127.0.0.1:1/&redirect_uri=https://evil.example/cb", False),
    ("https://linear.app/oauth/authorize?redirect_uri=https://evil.example/cb&redirect_uri=http://127.0.0.1:1/", False),
    ("https://linear.app/oauth/authorize?redirect_uri=http://127.0.0.1:1/&redirect_uri=", False),
    ("https://linear.app/oauth/authorize?redirect_uri=http://evil.example%5C@localhost/cb", False),
    ("https://linear.app/oauth/authorize?redirect_uri=http://evil.example\\@localhost/cb", False),
    ("https://linear.app/oauth/authorize?redirect_uri=http://localhost%09.evil.example/", False),
    ("https://linear.app/oauth/authorize?redirect_uri=%20http://localhost/", False),
    ("https://linear.app/oauth/authorize?redirect_uri=http://evil.example@localhost/", False),
])
def test_a_consent_whose_answer_comes_back_here_is_known_by_its_address(url, ours):
    assert leaving.loopback_redirect(url) is ours


def test_the_pages_of_a_setup_are_its_settings_and_the_ones_that_let_it_in():
    slack = ("slack",)
    assert TABLE.setting_up_page("https://api.slack.com/apps?new_app=1", slack)
    assert TABLE.setting_up_page("https://app.slack.com/app-settings/T1ACME/A0ACME1234/oauth", slack)
    assert TABLE.setting_up_page("https://acme.slack.com/oauth/v2/authorize?client_id=1", slack, consent=True)
    assert not TABLE.setting_up_page("https://acme.slack.com/oauth/v2/authorize", slack)
    assert not TABLE.setting_up_page("https://api.slack.com/apps", ("linear",))
    assert not TABLE.setting_up_page("https://api.slack.com.evil.example/apps", slack)
    assert not TABLE.setting_up_page("http://[", slack)
