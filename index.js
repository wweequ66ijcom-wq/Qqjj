import makeWASocket, {
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion
} from '@whiskeysockets/baileys'
import TelegramBot from 'node-telegram-bot-api'
import fs from 'node:fs'

// ضع القيم في Environment Variables في الاستضافة ولا تنشرها لأحد.
const TELEGRAM_TOKEN = process.env.TELEGRAM_TOKEN || ''
const OWNER_ID = Number(process.env.OWNER_ID || 0)
const AUTH_DIR = process.env.AUTH_DIR || './auth'

if (!TELEGRAM_TOKEN || !OWNER_ID) {
  console.error('يرجى ضبط TELEGRAM_TOKEN و OWNER_ID في متغيرات البيئة.')
  process.exit(1)
}

const bot = new TelegramBot(TELEGRAM_TOKEN, { polling: true })
let sock = null
let waReady = false
let starting = false
let pairingRequested = false
let pendingPairChat = null
let reconnectTimer = null
const waitingForPhone = new Set()

const isOwner = (msg) => Number(msg.from?.id) === OWNER_ID

function normalizePhone(raw) {
  return String(raw || '').replace(/\D/g, '')
}

async function startWhatsApp() {
  if (sock || starting) return sock
  starting = true
  try {
    fs.mkdirSync(AUTH_DIR, { recursive: true })
    const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR)
    const { version } = await fetchLatestBaileysVersion()

    sock = makeWASocket({
      version,
      auth: state,
      // لا نعرض QR؛ نطلب رمز الاقتران عند وصول حدث qr.
      browser: ['SCORPION BOT', 'Chrome', '1.0.0'],
      printQRInTerminal: false,
      markOnlineOnConnect: false
    })

    sock.ev.on('creds.update', saveCreds)
    sock.ev.on('connection.update', async ({ connection, qr, lastDisconnect }) => {
      // في وضع Pairing Code يصل حدث qr كإشارة أن المقبس جاهز لطلب الرمز.
      if (qr && pendingPairChat && !pairingRequested && !sock?.authState?.creds?.registered) {
        pairingRequested = true
        const chatId = pendingPairChat
        try {
          const code = await sock.requestPairingCode(pendingPairChat.phone)
          const formatted = String(code).match(/.{1,4}/g)?.join('-') || String(code)
          await bot.sendMessage(chatId.id,
            `رمز ربط واتساب الخاص بك:\n\n${formatted}\n\nافتح واتساب في هاتفك ثم: الأجهزة المرتبطة ← ربط جهاز ← الربط برقم الهاتف، ثم أدخل الرمز.\n\nلا تشارك الرمز مع أي شخص.`)
        } catch (error) {
          console.error('Pairing code error:', error)
          await bot.sendMessage(chatId.id, `تعذر إنشاء رمز الاقتران: ${error?.message || error}`)
          pendingPairChat = null
          pairingRequested = false
        }
      }

      if (connection === 'open') {
        waReady = true
        const chatId = pendingPairChat?.id
        pendingPairChat = null
        pairingRequested = false
        console.log('تم الاتصال بواتساب بنجاح.')
        if (chatId) await bot.sendMessage(chatId, 'تم ربط واتساب بنجاح وأصبح الاتصال نشطاً ✅')
      }

      if (connection === 'close') {
        waReady = false
        const code = lastDisconnect?.error?.output?.statusCode
        const wasLoggedOut = code === DisconnectReason.loggedOut
        console.log('انقطع اتصال واتساب. سبب الإغلاق:', code || 'غير معروف')
        sock = null
        pairingRequested = false
        if (wasLoggedOut) {
          pendingPairChat = null
          console.log('تم تسجيل الخروج. احذف مجلد auth فقط إذا أردت بدء ربط جديد.')
          if (pendingPairChat?.id) await bot.sendMessage(pendingPairChat.id, 'تم تسجيل خروج واتساب. ابدأ الربط من جديد.')
        } else if (!reconnectTimer) {
          reconnectTimer = setTimeout(() => {
            reconnectTimer = null
            startWhatsApp().catch(err => console.error('Reconnect error:', err))
          }, 3000)
        }
      }
    })
    return sock
  } finally {
    starting = false
  }
}

async function requestPairing(chatId, rawPhone) {
  const phone = normalizePhone(rawPhone)
  if (phone.length < 8 || phone.length > 15) {
    await bot.sendMessage(chatId, 'رقم الهاتف غير صحيح. أرسله مع مفتاح الدولة، أرقام فقط. مثال: 9665xxxxxxxx')
    return
  }
  if (waReady || sock?.authState?.creds?.registered) {
    await bot.sendMessage(chatId, 'يوجد حساب واتساب مربوط بالفعل. افصل الجهاز من واتساب أولاً إذا أردت ربط حساب آخر.')
    return
  }
  if (pendingPairChat) {
    await bot.sendMessage(chatId, 'يوجد طلب ربط قيد التنفيذ. انتظر الرمز أو اكتمال الاتصال أولاً.')
    return
  }

  pendingPairChat = { id: chatId, phone }
  pairingRequested = false
  await bot.sendMessage(chatId, 'جاري الاتصال بواتساب وطلب رمز الاقتران الحقيقي... انتظر قليلاً.')
  try {
    await startWhatsApp()
  } catch (error) {
    console.error('WhatsApp start error:', error)
    pendingPairChat = null
    await bot.sendMessage(chatId, `تعذر تشغيل اتصال واتساب: ${error?.message || error}`)
  }
}

bot.onText(/^\/start$/, async (msg) => {
  if (!isOwner(msg)) return bot.sendMessage(msg.chat.id, 'هذا البوت مخصص لمالكه فقط.')
  await bot.sendMessage(msg.chat.id,
    waReady ? 'واتساب متصل بالفعل ✅' : 'مرحباً بك. اضغط زر الربط ثم أرسل رقم واتساب مع مفتاح الدولة.',
    { reply_markup: { inline_keyboard: [[{ text: '🔗 ربط واتساب برقم الهاتف', callback_data: 'pair_whatsapp' }]] } })
})

bot.on('callback_query', async (query) => {
  const msg = query.message
  if (!msg || Number(query.from.id) !== OWNER_ID) {
    return bot.answerCallbackQuery(query.id, { text: 'غير مصرح لك.' })
  }
  if (query.data === 'pair_whatsapp') {
    waitingForPhone.add(msg.chat.id)
    await bot.answerCallbackQuery(query.id)
    await bot.sendMessage(msg.chat.id, 'أرسل رقم هاتف واتساب مع مفتاح الدولة، أرقام فقط. مثال: 9665xxxxxxxx')
  }
})

bot.on('message', async (msg) => {
  if (!msg.text || msg.text.startsWith('/')) return
  if (!isOwner(msg) || !waitingForPhone.has(msg.chat.id)) return
  waitingForPhone.delete(msg.chat.id)
  await requestPairing(msg.chat.id, msg.text.trim())
})

bot.on('polling_error', (error) => console.error('Telegram polling:', error.message))

// إذا كانت هناك جلسة محفوظة، يحاول استعادتها تلقائياً عند تشغيل البرنامج.
try {
  if (fs.existsSync(AUTH_DIR) && fs.readdirSync(AUTH_DIR).length > 0) {
    await startWhatsApp()
  }
} catch (error) {
  console.error('Session restore error:', error)
}

console.log('بوت تيليجرام يعمل. أرسل /start لربط واتساب برقم الهاتف.')
