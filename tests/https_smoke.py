"""Local Chrome check for separate HTTPS dashboard/API origins. No external services."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import os
import secrets
import subprocess
import sys
import tempfile
import time
import socket
from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

root = Path(__file__).resolve().parents[1]
front = root/"frontend"
host = "https://desk.tradex.test:18768"
api = "https://api.tradex.test:18769"
script = """
const {chromium}=require('@playwright/test')
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME,
   args:['--no-proxy-server','--host-resolver-rules=MAP desk.tradex.test 127.0.0.1, MAP api.tradex.test 127.0.0.1']})
 try{
 const page=await browser.newPage({ignoreHTTPSErrors:true})
 await page.route('**/*',r=>[process.env.WEB,process.env.API].includes(new URL(r.request().url()).origin)?r.continue():r.abort())
 page.on('requestfailed',r=>console.log(new URL(r.url()).pathname,r.failure().errorText))
 page.on('response',r=>console.log(new URL(r.url()).pathname,r.status()))
 page.on('websocket',ws=>ws.on('framereceived',()=>console.log('websocket message')))
 await page.goto(process.env.WEB)
 await page.locator('[name=login]').fill('testowner')
 await page.locator('[name=password]').fill(process.env.OWNER_PASSWORD)
 await page.getByRole('button',{name:'Sign in',exact:true}).click()
 await page.locator('main h1').waitFor()
 await page.getByText('Stream workspace',{exact:true}).click()
 await page.getByText(/Workspace stream on/).waitFor()
 await page.reload()
 await page.getByText('Fetch existing session',{exact:true}).click()
 await page.locator('main h1').waitFor()
 await page.locator('aside').getByText('Sign out').click()
 await page.locator('[name=login]').waitFor()
 console.log('PASS Chrome separate HTTPS origins, authenticated WSS updates, reload and sign out')
 }finally{await browser.close()}
})().catch(e=>{console.error(e.name, e.message.split('\\n')[0]); process.exitCode=1})
"""
with tempfile.TemporaryDirectory(prefix="tradex-https-") as tmp:
    folder=Path(tmp)
    for port in [18768,18769]:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",port))
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME,"*.tradex.test")])
    now=datetime.now(timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
          .not_valid_after(now+timedelta(days=1)).add_extension(x509.SubjectAlternativeName(
              [x509.DNSName("*.tradex.test")]),False).sign(key,hashes.SHA256()))
    (folder/"cert").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (folder/"key").write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
    env={k:v for k,v in os.environ.items() if k.upper() in
         "PATH SYSTEMROOT WINDIR TEMP TMP USERPROFILE APPDATA LOCALAPPDATA COMSPEC PATHEXT HOME PROGRAMFILES PROGRAMFILES(X86)".split()}
    subprocess.run(["node","node_modules/vite/bin/vite.js","build","--configLoader","native",
                    "--outDir",str(folder/"dist")],cwd=front,env=dict(env,VITE_API_ORIGIN=api),
                   check=True,stdout=subprocess.DEVNULL)
    password=secrets.token_hex(22)
    server_env=dict(env,PYTHON_DOTENV_DISABLED="1",APP_ENV="production",APP_DEBUG="false",
        COOKIE_SECURE="true",TRUSTED_HOSTS="api.tradex.test",TRUSTED_ORIGINS=host,OWNER_USERNAME="testowner",
        OWNER_PASSWORD=password,OWNER_EMAIL="testowner@example.org",JWT_SECRET=secrets.token_hex(36),
        CREDENTIALS_KEY=Fernet.generate_key().decode(),DATABASE_URL="sqlite:///"+(folder/"isolated.db").as_posix(),
        LIVE_TRADING_ENABLED="false",TRADING_MODE="paper")
    procs=[]
    try:
        for port,app,cwd in [(18769,"main:app",root/"backend"),(18768,"static:app",folder)]:
            (folder/"static.py").write_text("from starlette.staticfiles import StaticFiles\napp=StaticFiles(directory='dist',html=True)")
            procs.append(subprocess.Popen([sys.executable,"-m","uvicorn",app,"--host","127.0.0.1","--port",str(port),
                "--ssl-keyfile",str(folder/"key"),"--ssl-certfile",str(folder/"cert"),"--log-level","warning"],
                cwd=cwd,env=server_env if port==18769 else env))
            for _ in range(180):
                if procs[-1].poll() is not None:
                    raise RuntimeError("Local origin failed")
                with socket.socket() as s:
                    s.settimeout(.2)
                    if s.connect_ex(("127.0.0.1",port))==0:
                        break
                time.sleep(.2)
        subprocess.run(["node","-e",script],cwd=front,env=dict(env,WEB=host,API=api,OWNER_PASSWORD=password,
            CHROME="C:/Program Files/Google/Chrome/Application/chrome.exe"),timeout=110,check=True)
    finally:
        for proc in procs:
            proc.terminate()
            proc.wait()
