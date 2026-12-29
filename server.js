import 'dotenv/config';
import express from 'express';
import helmet from 'helmet';
import rateLimit from 'express-rate-limit';
import cookieParser from 'cookie-parser';
import jwt from 'jsonwebtoken';
import crypto from 'node:crypto';
import pg from 'pg';

const { Pool } = pg;
const app = express();
const PORT = process.env.PORT || 3000;
const pool = new Pool({ connectionString: process.env.DATABASE_URL, ssl: process.env.DATABASE_URL?.includes('render.com') ? { rejectUnauthorized: false } : undefined });
const required = ['DATABASE_URL','JWT_SECRET','TELEGRAM_BOT_TOKEN','TELEGRAM_BOT_USERNAME','TELEGRAM_LOGIN_BOT_TOKEN','ADMIN_TELEGRAM_ID'];
for (const k of required) if (!process.env[k]) console.warn(`Missing environment variable: ${k}`);

app.set('trust proxy', 1);
app.use(helmet({ contentSecurityPolicy: false }));
app.use(express.json({ limit:'1mb', verify:(req,res,buf)=>{ req.rawBody=Buffer.from(buf); } }));
app.use(cookieParser());
app.use('/api/', rateLimit({ windowMs:60_000, limit:100, standardHeaders:true, legacyHeaders:false }));

await pool.query(`
CREATE TABLE IF NOT EXISTS users (
 telegram_id BIGINT PRIMARY KEY, username TEXT, first_name TEXT, last_name TEXT,
 photo_url TEXT, is_banned BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS user_settings (
 telegram_id BIGINT PRIMARY KEY REFERENCES users(telegram_id) ON DELETE CASCADE,
 receipt_chat_id TEXT, updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS api_keys (
 id BIGSERIAL PRIMARY KEY, owner_id BIGINT REFERENCES users(telegram_id),
 label TEXT NOT NULL, key_hash TEXT UNIQUE NOT NULL, key_prefix TEXT NOT NULL,
 provider TEXT NOT NULL CHECK(provider IN ('aba','bakong')),
 active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS payments (
 id TEXT PRIMARY KEY, owner_id BIGINT REFERENCES users(telegram_id),
 provider TEXT NOT NULL, amount NUMERIC(18,2) NOT NULL, currency TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'Pending', provider_ref TEXT, verified_at TIMESTAMPTZ,
 created_at TIMESTAMPTZ DEFAULT NOW()
);
`);

const adminId = String(process.env.ADMIN_TELEGRAM_ID || '');
const botToken = process.env.TELEGRAM_BOT_TOKEN || '';
const botApi = (method, body) => fetch(`https://api.telegram.org/bot${botToken}/${method}`, {
 method:'POST', headers:{'content-type':'application/json'}, body:JSON.stringify(body)
});
const hash = v => crypto.createHash('sha256').update(v).digest('hex');
function verifyTelegramLogin(user) {
  if (!user || !user.hash || !user.id || !user.auth_date) return false;
  const authDate = Number(user.auth_date);
  if (!Number.isFinite(authDate) || Math.abs(Date.now()/1000-authDate)>300) return false;
  const check = Object.keys(user).filter(k=>k!=='hash' && user[k]!==undefined)
    .sort().map(k=>`${k}=${user[k]}`).join('\n');
  const secret = crypto.createHash('sha256').update(process.env.TELEGRAM_LOGIN_BOT_TOKEN || '').digest();
  const expected = crypto.createHmac('sha256',secret).update(check).digest('hex');
  return crypto.timingSafeEqual(Buffer.from(expected,'hex'),Buffer.from(String(user.hash),'hex'));
}
function auth(req,res,next) {
  try {
    const token=req.cookies.vbzz_session;
    const data=jwt.verify(token,process.env.JWT_SECRET);
    req.user=data; next();
  } catch { res.status(401).json({ok:false,error:'telegram_login_required'}); }
}
function admin(req,res,next) {
  if (String(req.user?.id)!==adminId) return res.status(403).json({ok:false,error:'admin_only'});
  next();
}
app.post('/api/auth/telegram', async (req,res) => {
  try {
    const u=req.body;
    if (!verifyTelegramLogin(u)) return res.status(401).json({ok:false,error:'telegram_signature_invalid_or_expired'});
    const result=await pool.query(
      `INSERT INTO users(telegram_id,username,first_name,last_name,photo_url)
       VALUES($1,$2,$3,$4,$5) ON CONFLICT(telegram_id) DO UPDATE SET
       username=EXCLUDED.username, first_name=EXCLUDED.first_name,
       last_name=EXCLUDED.last_name, photo_url=EXCLUDED.photo_url
       RETURNING is_banned`,[String(u.id),u.username||null,u.first_name||'',u.last_name||null,u.photo_url||null]);
    if (result.rows[0].is_banned) return res.status(403).json({ok:false,error:'account_banned'});
    const token=jwt.sign({id:String(u.id)},process.env.JWT_SECRET,{expiresIn:'7d'});
    res.cookie('vbzz_session',token,{httpOnly:true,secure:process.env.NODE_ENV==='production',sameSite:'lax',maxAge:7*86400000});
    res.json({ok:true});
  } catch(e) { console.error(e); res.status(500).json({ok:false,error:'server_error'}); }
});
app.post('/api/auth/logout',(req,res)=>{res.clearCookie('vbzz_session');res.json({ok:true});});
app.get('/api/me',auth,async(req,res)=>{
 const r=await pool.query('SELECT telegram_id,username,first_name,last_name,photo_url,is_banned,created_at FROM users WHERE telegram_id=$1',[req.user.id]);
 res.json({ok:true,user:r.rows[0],isAdmin:String(req.user.id)===adminId});
});

/* API keys are random and stored hashed. They cannot create real QR until an
   official provider adapter + merchant credentials are configured. */
app.post('/api/keys',auth,async(req,res)=>{
 const {label,provider}=req.body||{};
 if(!label || !['aba','bakong'].includes(provider)) return res.status(400).json({ok:false,error:'invalid_request'});
 const raw='VB_live_'+crypto.randomBytes(32).toString('hex');
 await pool.query('INSERT INTO api_keys(owner_id,label,key_hash,key_prefix,provider) VALUES($1,$2,$3,$4,$5)',
 [req.user.id,label,hash(raw),raw.slice(0,15),provider]);
 res.status(201).json({ok:true,api_key:raw,warning:'Store this key securely. Payment provider is not configured yet.'});
});
app.get('/api/keys',auth,async(req,res)=>{
 const r=await pool.query('SELECT id,label,key_prefix,provider,active,created_at FROM api_keys WHERE owner_id=$1 ORDER BY id DESC',[req.user.id]);
 res.json({ok:true,keys:r.rows});
});
app.delete('/api/keys/:id',auth,async(req,res)=>{
 await pool.query('UPDATE api_keys SET active=FALSE WHERE id=$1 AND owner_id=$2',[req.params.id,req.user.id]);
 res.json({ok:true});
});
app.get('/api/payments',auth,async(req,res)=>{
 const r=await pool.query('SELECT id,provider,amount,currency,status,created_at,verified_at FROM payments WHERE owner_id=$1 ORDER BY created_at DESC LIMIT 100',[req.user.id]);
 res.json({ok:true,payments:r.rows});
});
// KHQR PAY ABA adapter. Keep the provider key and webhook secret on the server only.
app.post('/api/v1/aba/create',auth,async(req,res)=>{
 try {
  if(!process.env.KHQRPAY_API_KEY) return res.status(503).json({ok:false,error:'khqrpay_api_key_missing'});
  const amount=Number(req.body?.amount);
  if(!Number.isFinite(amount) || amount<0.01 || amount>10000) return res.status(400).json({ok:false,error:'invalid_amount'});
  const orderKey=`vbzz-${req.user.id}-${crypto.randomUUID()}`;
  const webhookSecret=process.env.KHQRPAY_WEBHOOK_SECRET;
  const payload={amount,webhook:`${String(process.env.PUBLIC_BASE_URL||'').replace(/\/$/,'')}/khqr/webhook`};
  if(webhookSecret) payload.webhook_secret=webhookSecret;
  const upstream=await fetch('https://khqrpay.site/api/v1/aba/create',{
   method:'POST',headers:{Authorization:`Bearer ${process.env.KHQRPAY_API_KEY}`,'Content-Type':'application/json','Idempotency-Key':orderKey},
   body:JSON.stringify(payload),signal:AbortSignal.timeout(20000)
  });
  const data=await upstream.json().catch(()=>({ok:false,error:'invalid_provider_response'}));
  if(!upstream.ok || !data.ok || !data.id) return res.status(upstream.status||502).json({ok:false,error:data.error||'khqrpay_create_failed',message:data.msg||'KHQR PAY could not create the ABA QR.'});
  await pool.query(`INSERT INTO payments(id,owner_id,provider,amount,currency,status,provider_ref)
   VALUES($1,$2,'aba',$3,'USD',$4,$5) ON CONFLICT(id) DO NOTHING`,[String(data.id),req.user.id,amount,data.status||'Pending',String(data.id)]);
  res.status(201).json({ok:true,id:String(data.id),type:'aba',amount,status:data.status||'Pending',expires_at:data.expires_at,qr_image:data.qr_image||null,checkout_url:data.checkout_url||null,aba_deeplink:data.aba_deeplink||null,aba_deeplink_android:data.aba_deeplink_android||null});
 } catch(e) { console.error('KHQR PAY create error:',e); res.status(502).json({ok:false,error:'khqrpay_unavailable'}); }
});
app.post('/api/v1/bakong/create',auth,async(req,res)=>res.status(501).json({ok:false,error:'bakong_not_configured',message:'This build currently connects ABA through KHQR PAY only.'}));
app.get('/api/v1/payment/:id',auth,async(req,res)=>{
 try {
  const r=await pool.query('SELECT id,provider,amount,currency,status,verified_at FROM payments WHERE id=$1 AND owner_id=$2',[req.params.id,req.user.id]);
  if(!r.rowCount) return res.status(404).json({ok:false,error:'payment_not_found'});
  let payment=r.rows[0];
  if(process.env.KHQRPAY_API_KEY && payment.provider==='aba' && payment.status==='Pending') {
   const upstream=await fetch(`https://khqrpay.site/api/v1/payment?id=${encodeURIComponent(payment.id)}`,{headers:{Authorization:`Bearer ${process.env.KHQRPAY_API_KEY}`},signal:AbortSignal.timeout(12000)});
   const data=await upstream.json().catch(()=>({}));
   const remote=data.payment||data;
   if(upstream.ok && remote.status && Number(remote.amount)===Number(payment.amount) && ['Paid','Expired','Failed'].includes(remote.status)) {
    await pool.query(`UPDATE payments SET status=$1,verified_at=CASE WHEN $1='Paid' THEN NOW() ELSE verified_at END WHERE id=$2 AND owner_id=$3`,[remote.status,payment.id,req.user.id]);
    const fresh=await pool.query('SELECT id,provider,amount,currency,status,verified_at FROM payments WHERE id=$1 AND owner_id=$2',[payment.id,req.user.id]);
    payment=fresh.rows[0];
   }
  }
  res.json({ok:true,payment});
 } catch(e) { console.error('KHQR PAY status error:',e); res.status(502).json({ok:false,error:'payment_status_unavailable'}); }
});

// Signed KHQR PAY callback. The exact raw request body is used for HMAC verification.
app.post('/khqr/webhook',async(req,res)=>{
 try {
  const secret=process.env.KHQRPAY_WEBHOOK_SECRET||'';
  const signature=String(req.get('x-webhook-signature')||'');
  if(!secret || !signature.startsWith('sha256=') || !req.rawBody) return res.sendStatus(401);
  const expected='sha256='+crypto.createHmac('sha256',secret).update(req.rawBody).digest('hex');
  const a=Buffer.from(signature), b=Buffer.from(expected);
  if(a.length!==b.length || !crypto.timingSafeEqual(a,b)) return res.sendStatus(401);
  const event=req.body||{};
  if(event.event!=='payment.update' || !event.id || !['Paid','Expired','Failed'].includes(event.status)) return res.sendStatus(400);
  const existing=await pool.query(`SELECT owner_id,amount,status FROM payments WHERE id=$1 AND provider='aba'`,[String(event.id)]);
  if(!existing.rowCount || Number(existing.rows[0].amount)!==Number(event.amount)) return res.sendStatus(404);
  await pool.query(`UPDATE payments SET status=$1,verified_at=CASE WHEN $1='Paid' THEN NOW() ELSE verified_at END WHERE id=$2 AND provider='aba'`,[event.status,String(event.id)]);
  if(event.status==='Paid') {
   const group=await pool.query('SELECT receipt_chat_id FROM user_settings WHERE telegram_id=$1',[adminId]);
   const chat=group.rows[0]?.receipt_chat_id;
   if(chat && botToken) await botApi('sendMessage',{chat_id:chat,text:`✅ VBZZ PAY — ABA Payment Paid\nPayment ID: ${event.id}\nAmount: $${Number(event.amount).toFixed(2)} USD\nTime: ${event.time||'Confirmed'}`}).catch(()=>{});
  }
  res.sendStatus(200);
 } catch(e) { console.error('KHQR PAY webhook error:',e); res.sendStatus(500); }
});

/* Admin-only tools. Broadcast accepts text; media can be added using Telegram file_id. */
app.get('/api/admin/stats',auth,admin,async(req,res)=>{
 const [u,p]=await Promise.all([pool.query('SELECT COUNT(*)::int AS total,COUNT(*) FILTER(WHERE is_banned)::int AS banned FROM users'),pool.query('SELECT COUNT(*)::int AS total,COUNT(*) FILTER(WHERE status=$1)::int AS paid FROM payments',['Paid'])]);
 res.json({ok:true,users:u.rows[0],payments:p.rows[0]});
});
app.get('/api/admin/users',auth,admin,async(req,res)=>{
 const r=await pool.query('SELECT telegram_id,username,first_name,is_banned,created_at FROM users ORDER BY created_at DESC LIMIT 500');
 res.json({ok:true,users:r.rows});
});
app.post('/api/admin/ban',auth,admin,async(req,res)=>{
 const {telegram_id,banned}=req.body||{};
 await pool.query('UPDATE users SET is_banned=$1 WHERE telegram_id=$2',[!!banned,String(telegram_id)]);
 res.json({ok:true});
});
app.post('/api/admin/broadcast',auth,admin,async(req,res)=>{
 const {text:message}=req.body||{};
 if(!message || message.length>4000) return res.status(400).json({ok:false,error:'invalid_message'});
 const r=await pool.query('SELECT telegram_id FROM users WHERE is_banned=FALSE');
 let sent=0,failed=0;
 for(const row of r.rows) {
  try { const x=await botApi('sendMessage',{chat_id:String(row.telegram_id),text:message}); const j=await x.json(); if(j.ok)sent++;else failed++; }
  catch { failed++; }
 }
 res.json({ok:true,sent,failed});
});

/* Telegram bot webhook: set WEBHOOK_SECRET in Render and register webhook URL. */
app.post('/telegram/webhook',async(req,res)=>{
 if(req.get('x-telegram-bot-api-secret-token')!==process.env.TELEGRAM_WEBHOOK_SECRET) return res.sendStatus(401);
 res.sendStatus(200);
 const m=req.body?.message;
 if(!m?.text || !botToken) return;
 const from=String(m.from?.id||''), chat=String(m.chat?.id||'');
 const isAdmin=from===adminId;
 const text=m.text.trim();
 if(text==='/start') {
  await botApi('sendMessage',{chat_id:chat,text:'សូមស្វាគមន៍ VBZZ PAY។ ចូល Website ដើម្បីភ្ជាប់ Telegram Account និងគ្រប់គ្រង API។',reply_markup:{keyboard:[[{text:'🔑 API Key'},{text:'👤 Account'}],[{text:'📄 API Docs'},{text:'🧾 ប្រវត្តិការទូទាត់'}],...(isAdmin?[[{text:'⚙️ ADMIN'},{text:'📊 ស្ថិតិ'}]]:[])],resize_keyboard:true}});
 } else if(text==='/setgroup') {
  if(!isAdmin) return botApi('sendMessage',{chat_id:chat,text:'Admin only.'});
  await pool.query(`INSERT INTO user_settings(telegram_id,receipt_chat_id) VALUES($1,$2) ON CONFLICT(telegram_id) DO UPDATE SET receipt_chat_id=EXCLUDED.receipt_chat_id,updated_at=NOW()`,[adminId,chat]);
  await botApi('sendMessage',{chat_id:chat,text:`បានកំណត់ Group ID: ${chat}`});
 } else if(text==='⚙️ ADMIN' && isAdmin) {
  await botApi('sendMessage',{chat_id:chat,text:'Admin: /stats — ស្ថិតិ, /users — ចំនួនអ្នកប្រើ'});
 } else if(text==='/stats' && isAdmin) {
  const r=await pool.query('SELECT COUNT(*)::int AS n FROM users');
  await botApi('sendMessage',{chat_id:chat,text:`Users: ${r.rows[0].n}`});
 } else if(text==='🔑 API Key') {
  await botApi('sendMessage',{chat_id:chat,text:'សូមចូល Website → API Keys ដើម្បីបង្កើត key។ Payment provider ត្រូវកំណត់ជាមុន។'});
 } else if(text==='📄 API Docs') {
  await botApi('sendMessage',{chat_id:chat,text:`API Docs: ${process.env.PUBLIC_BASE_URL||''}/#docs`});
 }
});
app.use(express.static('public'));
app.get('*',(req,res)=>res.sendFile(process.cwd()+'/public/index.html'));
app.listen(PORT,()=>console.log(`VBZZ PAY server listening on ${PORT}`));
