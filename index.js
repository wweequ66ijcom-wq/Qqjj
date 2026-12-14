
import makeWASocket, {
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion
} from '@whiskeysockets/baileys'

import TelegramBot from 'node-telegram-bot-api'
import fs from 'node:fs'

const TELEGRAM_TOKEN =  '8242493662:AAEuhjLSkdjjl-S10IU1XU77TBouaMPdOX0'
const OWNER_ID = 8481658827
const AUTH_DIR = process.env.AUTH_DIR || './auth'

if (!TELEGRAM_TOKEN || !OWNER_ID) {
  console.error('يرجى ضبط TELEGRAM_TOKEN و OWNER_ID')
  process.exit(1)
}

const bot = new TelegramBot(TELEGRAM_TOKEN, {
  polling: true
})

let sock = null
let waReady = false
let starting = false
let reconnectTimer = null
let pendingPairChat = null
let pairingInProgress = false
let connectionGeneration = 0

const waitingForPhone = new Set()

const isOwner = (msg) =>
  Number(msg.from?.id) === OWNER_ID

function normalizePhone(raw) {
  return String(raw || '').replace(/\D/g, '')
}

function isRegistered(state) {
  return Boolean(state?.creds?.registered)
}

async function startWhatsApp() {
  if (sock) return sock

  if (starting) {
    while (starting) {
      await new Promise(resolve => setTimeout(resolve, 200))
    }

    if (sock) return sock
  }

  starting = true
  const generation = ++connectionGeneration

  try {
    fs.mkdirSync(AUTH_DIR, { recursive: true })

    const { state, saveCreds } =
      await useMultiFileAuthState(AUTH_DIR)

    const { version } =
      await fetchLatestBaileysVersion()

    const currentSock = makeWASocket({
      version,
      auth: state,
      browser: ['SCORPION BOT', 'Chrome', '1.0.0'],
      printQRInTerminal: false,
      markOnlineOnConnect: false
    })

    sock = currentSock

    currentSock.ev.on('creds.update', saveCreds)

    currentSock.ev.on(
      'connection.update',
      async ({ connection, qr, lastDisconnect }) => {

        if (
          generation !== connectionGeneration ||
          sock !== currentSock
        ) return

        // طلب رمز الاقتران
        if (
          qr &&
          pendingPairChat &&
          !pairingInProgress &&
          !isRegistered(state)
        ) {
          pairingInProgress = true

          const request = pendingPairChat

          try {
            const code =
              await currentSock.requestPairingCode(
                request.phone
              )

            const formatted =
              String(code).match(/.{1,4}/g)?.join('-') ||
              String(code)

            await bot.sendMessage(
              request.chatId,
              `رمز ربط واتساب الخاص بك:

${formatted}

افتح واتساب في هاتفك ثم:
الأجهزة المرتبطة ← ربط جهاز ← الربط برقم الهاتف.

أدخل الرمز الذي وصلك.

لا تشارك الرمز مع أي شخص.`
            )

          } catch (error) {
            console.error('Pairing code error:', error)

            await bot.sendMessage(
              request.chatId,
              `تعذر إنشاء رمز الاقتران:
${error?.message || error}`
            )

            pendingPairChat = null
            pairingInProgress = false
          }
        }

        // نجاح الاتصال
        if (connection === 'open') {
          waReady = true

          const request = pendingPairChat

          pendingPairChat = null
          pairingInProgress = false

          console.log('تم الاتصال بواتساب بنجاح.')

          if (request) {
            await bot.sendMessage(
              request.chatId,
              'تم ربط واتساب بنجاح وأصبح الاتصال نشطاً ✅'
            )
          }
        }

        // انقطاع الاتصال
        if (connection === 'close') {
          waReady = false

          const request = pendingPairChat

          const statusCode =
            lastDisconnect?.error?.output?.statusCode

          const loggedOut =
            statusCode === DisconnectReason.loggedOut

          console.log(
            'انقطع اتصال واتساب:',
            statusCode || 'غير معروف'
          )

          sock = null
          pairingInProgress = false
          connectionGeneration++

          if (loggedOut) {
            pendingPairChat = null

            if (request) {
              await bot.sendMessage(
                request.chatId,
                'تم تسجيل خروج واتساب. أرسل /start وابدأ الربط من جديد.'
              )
            }

          } else if (!reconnectTimer) {

            reconnectTimer = setTimeout(async () => {
              reconnectTimer = null

              try {
                await startWhatsApp()
              } catch (error) {
                console.error('Reconnect error:', error)
              }

            }, 3000)
          }
        }
      }
    )

    return currentSock

  } finally {
    starting = false
  }
}

async function requestPairing(chatId, rawPhone) {

  const phone = normalizePhone(rawPhone)

  if (phone.length < 8 || phone.length > 15) {
    await bot.sendMessage(
      chatId,
      'رقم الهاتف غير صحيح. أرسله مع مفتاح الدولة. مثال: 9665xxxxxxxx'
    )
    return
  }

  if (pendingPairChat) {
    await bot.sendMessage(
      chatId,
      'يوجد طلب ربط قيد التنفيذ. انتظر انتهاءه أولاً.'
    )
    return
  }

  try {
    fs.mkdirSync(AUTH_DIR, { recursive: true })

    const { state } =
      await useMultiFileAuthState(AUTH_DIR)

    if (isRegistered(state)) {
      await bot.sendMessage(
        chatId,
        'يوجد حساب واتساب مربوط بالفعل. لتغيير الرقم، سجّل خروج الجهاز القديم واحذف مجلد auth بعد التأكد من أنك لا تحتاج جلسته.'
      )
      return
    }

    pendingPairChat = {
      chatId,
      phone
    }

    pairingInProgress = false

    await bot.sendMessage(
      chatId,
      'جاري تجهيز اتصال واتساب وطلب رمز الاقتران...'
    )

    const currentSock = await startWhatsApp()

    if (!currentSock) {
      throw new Error('تعذر إنشاء اتصال واتساب.')
    }

  } catch (error) {
    console.error('WhatsApp start error:', error)

    pendingPairChat = null
    pairingInProgress = false

    await bot.sendMessage(
      chatId,
      `تعذر تشغيل اتصال واتساب:
${error?.message || error}`
    )
  }
}

// أمر البداية
bot.onText(/^\/start$/, async (msg) => {

  if (!isOwner(msg)) {
    await bot.sendMessage(
      msg.chat.id,
      'هذا البوت مخصص لمالكه فقط.'
    )
    return
  }

  await bot.sendMessage(
    msg.chat.id,

    waReady
      ? 'واتساب متصل بالفعل ✅'
      : 'مرحباً بك. اضغط زر ربط واتساب ثم أرسل رقمك مع مفتاح الدولة.',

    {
      reply_markup: {
        inline_keyboard: [[
          {
            text: '🔗 ربط واتساب برقم الهاتف',
            callback_data: 'pair_whatsapp'
          }
        ]]
      }
    }
  )
})

// زر الربط
bot.on('callback_query', async (query) => {

  const msg = query.message

  if (!msg || Number(query.from.id) !== OWNER_ID) {
    await bot.answerCallbackQuery(
      query.id,
      { text: 'غير مصرح لك.' }
    )
    return
  }

  if (query.data === 'pair_whatsapp') {

    waitingForPhone.add(msg.chat.id)

    await bot.answerCallbackQuery(query.id)

    await bot.sendMessage(
      msg.chat.id,
      'أرسل رقم هاتف واتساب مع مفتاح الدولة، أرقام فقط. مثال: 9665xxxxxxxx'
    )
  }
})

// استقبال رقم الهاتف
bot.on('message', async (msg) => {

  if (!msg.text || msg.text.startsWith('/')) return

  if (
    !isOwner(msg) ||
    !waitingForPhone.has(msg.chat.id)
  ) return

  waitingForPhone.delete(msg.chat.id)

  await requestPairing(
    msg.chat.id,
    msg.text.trim()
  )
})

// أخطاء تيليجرام
bot.on('polling_error', (error) => {
  console.error('Telegram polling:', error.message)
})

// استعادة الجلسة المحفوظة
try {

  if (
    fs.existsSync(AUTH_DIR) &&
    fs.readdirSync(AUTH_DIR).length > 0
  ) {

    const { state } =
      await useMultiFileAuthState(AUTH_DIR)

    if (isRegistered(state)) {
      await startWhatsApp()
    }
  }

} catch (error) {
  console.error('Session restore error:', error)
}

console.log(
  'بوت تيليجرام يعمل. أرسل /start لربط واتساب برقم الهاتف.'
)
