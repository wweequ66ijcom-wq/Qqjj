import makeWASocket, {
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion
} from 'toxic-baileys'
import TelegramBot from 'node-telegram-bot-api'

// ====== الإعدادات (عدّل هنا فقط) ======
const TELEGRAM_TOKEN = process.env.TELEGRAM_TOKEN || 'ضع_توكن_تلجرام_هنا'
// رقم حسابك في تلجرام (أرسل /start للبوت وسيعرض لك رقمك). البوت يرد عليك أنت فقط.
const OWNER_ID = Number(process.env.OWNER_ID || 0)
// =====================================

if (!TELEGRAM_TOKEN || TELEGRAM_TOKEN.includes('ضع_توكن')) {
  console.error('ضع توكن تلجرام في أعلى index.js (TELEGRAM_TOKEN).')
  process.exit(1)
}

const bot = new TelegramBot(TELEGRAM_TOKEN, { polling: true })
let sock = null
let waReady = false

async function startWhatsApp () {
  const { state, saveCreds } = await useMultiFileAuthState('./auth')
  const { version } = await fetchLatestBaileysVersion()

  sock = makeWASocket({
    version,
    auth: state,
    printQRInTerminal: true,
    browser: ['Username Number Lookup', 'Chrome', '1.1.0']
  })

  sock.ev.on('creds.update', saveCreds)
  sock.ev.on('connection.update', ({ connection, lastDisconnect }) => {
    if (connection === 'open') {
      waReady = true
      console.log('تم الاتصال بواتساب.')
    }
    if (connection === 'close') {
      waReady = false
      const code = lastDisconnect?.error?.output?.statusCode
      if (code === DisconnectReason.loggedOut) {
        console.log('تم تسجيل الخروج. احذف مجلد auth وأعد التشغيل لربط الحساب من جديد.')
      } else {
        console.log('انقطع الاتصال، إعادة المحاولة...')
        startWhatsApp()
      }
    }
  })
}

async function lookup (username) {
  const found = await sock.findUserByUsername(username)
  if (!found?.jid) return 'لم يعثر واتساب على هذا اليوزر.'

  const jid = found.jid
  if (jid.endsWith('@s.whatsapp.net') || jid.endsWith('@hosted')) {
    return `الرقم المرتبط باليوزر: +${jid.split('@')[0].split(':')[0]}`
  }
  if (jid.endsWith('@lid')) {
    const pnJid = await sock.signalRepository.lidMapping.getPNForLID(jid)
    if (pnJid && (pnJid.endsWith('@s.whatsapp.net') || pnJid.endsWith('@hosted'))) {
      return `الرقم المرتبط باليوزر: +${pnJid.split('@')[0].split(':')[0]}`
    }
    return 'تم العثور على اليوزر، لكن واتساب لم يوفّر رقم الهاتف.'
  }
  return `تم العثور على الحساب بمعرّف: ${jid}، لكنه لا يتضمن رقم هاتف.`
}

bot.on('message', async (msg) => {
  const chatId = msg.chat.id
  const text = (msg.text || '').trim()

  if (msg.from.id !== OWNER_ID) {
    return bot.sendMessage(chatId, `غير مصرح. رقمك: ${msg.from.id}\nضعه في OWNER_ID داخل index.js ثم أعد التشغيل.`)
  }
  if (text === '/start') return bot.sendMessage(chatId, 'أرسل يوزر واتساب (مع @ أو بدونها) للبحث.')
  if (!waReady) return bot.sendMessage(chatId, 'واتساب غير متصل بعد. امسح رمز QR في الطرفية.')

  const username = text.replace(/^@/, '').trim()
  if (!/^[a-zA-Z0-9._-]{1,64}$/.test(username)) {
    return bot.sendMessage(chatId, 'صيغة اليوزر غير صحيحة.')
  }

  try {
    bot.sendMessage(chatId, await lookup(username))
  } catch (e) {
    bot.sendMessage(chatId, `فشل البحث: ${e?.message || e}`)
  }
})

bot.on('polling_error', (e) => console.error('Telegram:', e.message))

await startWhatsApp()
console.log('بوت تلجرام يعمل.')
