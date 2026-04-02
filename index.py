from flask import Flask, redirect, url_for, request, jsonify
import asyncio
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
from google.protobuf.json_format import MessageToJson
import binascii
import aiohttp
import requests
import json
import like_pb2
import like_count_pb2
import uid_generator_pb2
from google.protobuf.message import DecodeError
import random
import sqlite3
from datetime import datetime, timedelta
import secrets
import threading
import time
import os
from google.protobuf.descriptor_pb2 import DescriptorProto, FieldDescriptorProto
from google.protobuf.descriptor import MakeDescriptor
from google.protobuf.message_factory import GetMessageClass
import urllib3
from functools import lru_cache
import logging
from functools import wraps
import my_pb2
import output_pb2
from colorama import Fore, Style, init
import warnings
from urllib3.exceptions import InsecureRequestWarning

# تعطيل تحذيرات SSL لتحسين الأداء
warnings.filterwarnings("ignore", category=InsecureRequestWarning)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

AES_KEY = b'Yg&tc%DEuh6%Zc^8'
AES_IV = b'6oyZDr22E3ychjM%'

init(autoreset=True)

app = Flask(__name__)

# تقليل مستوى التسجيل (Logging) لتوفير الموارد
logging.basicConfig(level=logging.ERROR)
logger = logging.getLogger(__name__)

# === إعدادات الأداء ===
# كابح (Semaphore) لمنع استهلاك المعالج، يسمح بـ 50 عملية متزامنة فقط
CONCURRENT_LIMIT = asyncio.Semaphore(50)

# متغيرات تتبع الحسابات
processed_accounts = set()
used_accounts = {}

# تنظيف الحسابات القديمة كل دقيقة
def cleanup_expired_accounts():
    while True:
        try:
            current_time = datetime.now()
            keys_to_remove = []
            for account_key, account_data in used_accounts.items():
                added_time = account_data['timestamp']
                if current_time - added_time > timedelta(hours=24):
                    keys_to_remove.append(account_key)
            
            for key in keys_to_remove:
                used_accounts.pop(key, None)
                processed_accounts.discard(key)
        except Exception:
            pass
        time.sleep(60)

threading.Thread(target=cleanup_expired_accounts, daemon=True).start()

####    LIKE PART    ####

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 EdgiOS/124.0.2478.50 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPad; CPU OS 17_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; SM-S911B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.82 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Opera/9.80 (Windows NT 6.0) Presto/2.12.388 Version/12.14",
    "Mozilla/5.0 (Windows NT 10.0; Trident/7.0; rv:11.0) like Gecko",
    "Mozilla/5.0 (Windows NT 6.1; WOW64; Trident/7.0; rv:11.0) like Gecko",
    "Mozilla/5.0 (compatible; MSIE 10.0; Windows NT 6.1; Trident/6.0)",
    "Mozilla/5.0 (Windows NT 6.1; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/60.0.3112.90 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/63.0.3239.132 Safari/537.36",
    "Mozilla/5.0 (Windows NT 5.1; rv:52.0) Gecko/20100101 Firefox/52.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Ubuntu Chromium/65.0.3325.181 Chrome/65.0.3325.181 Safari/537.36",
    "Mozilla/5.0 (Linux; Android 7.0; Moto G (5) Build/NPPS25.137-93-14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/64.0.3282.137 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 11_2_6 like Mac OS X) AppleWebKit/604.5.6 (KHTML, like Gecko) Version/11.0 Mobile/15D100 Safari/604.1",
    "Mozilla/5.0 (iPad; CPU OS 11_2_6 like Mac OS X) AppleWebKit/604.5.6 (KHTML, like Gecko) Version/11.0 Mobile/15D100 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 8.0.0; Pixel 2 XL Build/OPD1.170816.004) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/67.0.3396.87 Mobile Safari/537.36",
    "Mozilla/5.0 (BlackBerry; U; BlackBerry 9900; en) AppleWebKit/534.11+ (KHTML, like Gecko) Version/7.1.0.346 Mobile Safari/534.11+",
    "Mozilla/5.0 (Windows Phone 10.0; Android 6.0.1; Microsoft; RM-1152) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/52.0.2743.116 Mobile Safari/537.36 Edge/15.15254",
    "Mozilla/5.0 (Linux; Android 6.0.1; SAMSUNG SM-G570M Build/MMB29K) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/4.0 Chrome/44.0.2403.133 Mobile Safari/537.36",
    "Mozilla/5.0 (PlayStation 4 5.55) AppleWebKit/601.2 (KHTML, like Gecko)",
    "Mozilla/5.0 (Nintendo Switch; WifiWebAuthApplet) AppleWebKit/601.6 (KHTML, like Gecko) NF/4.0.0.5.9 NintendoBrowser/5.1.0.13341",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/64.0.3282.140 Safari/537.36 Edge/17.17134",
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; Bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "Mozilla/5.0 (compatible; Yahoo! Slurp; http://help.yahoo.com/help/us/ysearch/slurp)",
    "Mozilla/5.0 (X11; U; Linux i686; en-US; rv:1.9.0.4) Gecko/20100101 Firefox/4.0",
    "Mozilla/5.0 (Macintosh; U; Intel Mac OS X 10.6; en; rv:1.9.0.18) Gecko/2010021619 Camino/2.0.2 (like Firefox/3.0.18)",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/44.0.2403.157 Safari/537.36",
    "Mozilla/5.0 (Windows NT 6.1; WOW64; rv:40.0) Gecko/20100101 Firefox/40.1",
    "Mozilla/5.0 (Windows NT 6.3; rv:36.0) Gecko/20100101 Firefox/36.0",
    "Mozilla/5.0 (Windows NT 10.0; WOW64; Trident/7.0; rv:11.0) like Gecko",
    "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/47.0.2526.111 Safari/537.36",
    "Mozilla/5.0 (X11; CrOS x86_64 8172.45.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/51.0.2704.64 Safari/537.36",
    "Mozilla/5.0 (Linux; Android 5.1.1; SM-G928X Build/LMY47X) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/47.0.2526.83 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 10_3_1 like Mac OS X) AppleWebKit/603.1.30 (KHTML, like Gecko) Version/10.0 Mobile/14E304 Safari/602.1",
    "Mozilla/5.0 (iPad; CPU OS 8_4_1 like Mac OS X) AppleWebKit/600.1.4 (KHTML, like Gecko) Version/8.0 Mobile/12H321 Safari/600.1.4",
    "Mozilla/5.0 (BB10; Touch) AppleWebKit/537.35+ (KHTML, like Gecko) Version/10.3.3.2205 Mobile Safari/537.35+",
    "Mozilla/5.0 (Windows NT 6.1; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/66.0.3359.181 Safari/537.36",
    "Mozilla/5.0 (Windows NT 6.1; WOW64; rv:54.0) Gecko/20100101 Firefox/54.0",
    "Mozilla/5.0 (Windows NT 6.3; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/60.0.3112.113 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_12_6) AppleWebKit/603.3.8 (KHTML, like Gecko) Version/10.1.2 Safari/603.3.8",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/69.0.3497.100 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/76.0.3809.100 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:69.0) Gecko/20100101 Firefox/69.0",
    "Mozilla/5.0 (X11; Fedora; Linux x86_64; rv:60.0) Gecko/20100101 Firefox/60.0",
    "Mozilla/5.0 (Linux; Android 9; Pixel 3 XL) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/76.0.3809.111 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 10; SM-G960F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/78.0.3904.96 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 13_2_3 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/13.0.3 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPad; CPU OS 12_4_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/12.1.2 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Xbox One; ) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/52.0.2743.116 Safari/537.36 Edge/15.15063",
    "Mozilla/5.0 (PlayStation 4 7.02) AppleWebKit/605.1.15 (KHTML, like Gecko)",
    "Mozilla/5.0 (Nintendo Switch; WifiWebAuthApplet) AppleWebKit/601.6 (KHTML, like Gecko) NF/4.0.0.5.10 NintendoBrowser/5.1.0.13343",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/86.0.4240.198 Safari/537.36 Edg/86.0.622.69",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/87.0.4280.66 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/88.0.4324.150 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:85.0) Gecko/20100101 Firefox/85.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0.3 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 11; Pixel 4 XL) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/89.0.4389.82 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 14_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0.3 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPad; CPU OS 14_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0 Mobile/15E148 Safari/604.1"
]

class UserAgentRotator:
    def __init__(self, agents):
        self.agents = agents
        self.counter = 0
        self.lock = threading.Lock()
        self.current_index = random.randint(0, len(agents) - 1)
    
    def get_next(self):
        with self.lock:
            self.counter += 1
            if self.counter % 5 == 0:
                self.current_index = (self.current_index + 1) % len(self.agents)
            return self.agents[self.current_index]

agent_rotator = UserAgentRotator(USER_AGENTS)

def load_tokens(server_name):
    try:
        filename = "token_ind.json" if server_name == "Pajeet" else "token_bd.json"
        if os.path.exists(filename):
            with open(filename, "r") as f:
                return json.load(f)
        return None
    except Exception as e:
        return None

def encrypt_message(plaintext):
    try:
        cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_IV)
        padded_message = pad(plaintext, AES.block_size)
        encrypted_message = cipher.encrypt(padded_message)
        return binascii.hexlify(encrypted_message).decode('utf-8')
    except Exception:
        return None

def create_protobuf_message(user_id, region):
    try:
        message = like_pb2.like()
        message.uid = int(user_id)
        message.region = region
        return message.SerializeToString()
    except Exception:
        return None

# دالة إرسال الطلب المحسنة (تستخدم الجلسة المفتوحة + كابح العمليات)
async def send_request(session, encrypted_uid, token, url):
    try:
        edata = bytes.fromhex(encrypted_uid)
        headers = {
            'User-Agent': agent_rotator.get_next(),
            'Connection': "keep-alive",
            'Accept-Encoding': "gzip",
            'Authorization': f"Bearer {token}",
            'Content-Type': "application/x-www-form-urlencoded",
            'X-Unity-Version': "2018.4.11f1",
            'X-GA': "v1 1",
            'ReleaseVersion': "OB52"
        }
        
        async with CONCURRENT_LIMIT:
            async with session.post(url, data=edata, headers=headers) as response:
                if response.status != 200:
                    return response.status
                await response.read()
                return response.status
    except Exception:
        return None

token_tracker = {}

# دالة إدارة الدفعة (تفتح جلسة واحدة لـ 125 طلب)
async def send_multiple_requests(uid, server_name, url):
    global token_tracker
    try:
        protobuf_message = create_protobuf_message(uid, server_name)
        if not protobuf_message: return None

        encrypted_uid = encrypt_message(protobuf_message)
        if not encrypted_uid: return None

        tokens = load_tokens(server_name)
        if not tokens or len(tokens) < 125: return None

        total_tokens = len(tokens)
        batch_size = 125
        
        if server_name not in token_tracker:
            token_tracker[server_name] = 0

        start_idx = token_tracker[server_name]
        end_idx = start_idx + batch_size
        
        if end_idx > total_tokens:
            selected_tokens = tokens[start_idx:] + tokens[:end_idx % total_tokens]
            token_tracker[server_name] = end_idx % total_tokens
        else:
            selected_tokens = tokens[start_idx:end_idx]
            token_tracker[server_name] = end_idx

        # تحسين TCP لعدم فحص SSL وللسرعة
        connector = aiohttp.TCPConnector(limit=0, ssl=False, ttl_dns_cache=300)
        timeout = aiohttp.ClientTimeout(total=15)

        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            tasks = [send_request(session, encrypted_uid, t["token"], url) for t in selected_tokens]
            return await asyncio.gather(*tasks, return_exceptions=True)

    except Exception:
        return None

def create_protobuf(uid):
    try:
        message = uid_generator_pb2.uid_generator()
        message.saturn_ = int(uid)
        message.garena = 1
        return message.SerializeToString()
    except Exception:
        return None

def enc(uid):
    pb = create_protobuf(uid)
    return encrypt_message(pb) if pb else None

def make_request(encrypt, server_name, token):
    try:
        url = "https://clientbp.ggblueshark.com/GetPlayerPersonalShow"
        edata = bytes.fromhex(encrypt)
        headers = {
            'User-Agent': agent_rotator.get_next(),
            'Authorization': f"Bearer {token}",
            'Content-Type': "application/x-www-form-urlencoded",
            'X-Unity-Version': "2018.4.11f1",
            'X-GA': "v1 1",
            'ReleaseVersion': "OB52"
        }
        # إضافة timeout وتجاهل SSL verify
        response = requests.post(url, data=edata, headers=headers, verify=False, timeout=5)
        
        if response.status_code == 200:
            return decode_protobuf(bytes.fromhex(response.content.hex()))
        return None
    except Exception:
        return None

def decode_protobuf(binary):
    try:
        items = like_count_pb2.Info()
        items.ParseFromString(binary)
        return items
    except Exception:
        return None

@app.route('/getlikes', methods=['GET'])
def handle_requests():
    uid = request.args.get("uid")
    server_name = "bd"
    
    if not uid:
        return jsonify({"error": "UID Required"}), 400

    try:
        tokens = load_tokens(server_name)
        if not tokens: return jsonify({"error": "Tokens Error"}), 500
        
        token = tokens[0]['token']
        encrypted_uid = enc(uid)
        
        before = make_request(encrypted_uid, server_name, token)
        if not before:
            return jsonify({"error": "Invalid UID/Network"}), 400
            
        data_before = json.loads(MessageToJson(before))
        before_like = int(data_before.get('AccountInfo', {}).get('Likes', 0))

        if server_name == "IND":
            url = "https://client.ind.freefiremobile.com/LikeProfile"
        elif server_name in {"BR", "US", "SAC", "NA"}:
            url = "https://client.us.freefiremobile.com/LikeProfile"
        else:
            url = "https://clientbp.ggblueshark.com/LikeProfile"

        asyncio.run(send_multiple_requests(uid, server_name, url))

        after = make_request(encrypted_uid, server_name, token)
        if not after:
            return jsonify({"msg": "Likes sent, updated count fetch failed."})
            
        data_after = json.loads(MessageToJson(after))
        after_like = int(data_after.get('AccountInfo', {}).get('Likes', 0))
        
        result = {
            "LikesGivenByAPI": after_like - before_like,
            "LikesafterCommand": after_like,
            "LikesbeforeCommand": before_like,
            "PlayerNickname": data_after.get('AccountInfo', {}).get('PlayerNickname', ''),
            "UID": int(data_after.get('AccountInfo', {}).get('UID', 0)),
            "status": 1 if (after_like - before_like) != 0 else 2
        }
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/account_details', methods=['GET'])
def get_account_details():
    try:
        uid = request.args.get('uid')
        api_key = request.args.get('api_key')
        VALID_API_KEYS = os.environ.get('API_KEYS', '').split(',')

        if not uid or not api_key or api_key not in VALID_API_KEYS:
            return jsonify({"error": "Invalid Request"}), 400

        server_name = "bd"
        tokens = load_tokens(server_name)
        if not tokens: return jsonify({"error": "System Error"}), 500

        encrypted_uid = enc(uid)
        account_info = make_request(encrypted_uid, server_name, tokens[0]['token'])
        
        if account_info:
            data = json.loads(MessageToJson(account_info))
            return jsonify({
                "status": "success",
                "uid": uid,
                "player_nickname": data.get('AccountInfo', {}).get('PlayerNickname', ''),
                "likes": int(data.get('AccountInfo', {}).get('Likes', 0)),
                "region": server_name,
                "timestamp": datetime.now().isoformat()
            })
        return jsonify({"error": "Fetch Failed"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500

####    OTHER PARTS    ####

@app.route('/')
def home():
    return redirect('https://t.me/sponge_st11')

@app.route('/owner')
def about():
    return redirect('https://linktr.ee/sponge_st1')

@app.route('/contact')
def contact():
    return redirect('https://t.me/sponge_st11')

#### JWT GEN ####

def get_token(password, uid):
    url = "https://ffmconnect.live.gop.garenanow.com/oauth/guest/token/grant"
    headers = {
        "Host": "100067.connect.garena.com",
        "User-Agent": agent_rotator.get_next(),
        "Content-Type": "application/x-www-form-urlencoded",
        "Connection": "close"
    }
    data = {
        "uid": uid,
        "password": password,
        "response_type": "token",
        "client_type": "2",
        "client_secret": "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3",
        "client_id": "100067"
    }
    try:
        response = requests.post(url, headers=headers, data=data, timeout=5)
        if response.status_code == 200:
            return response.json()
    except Exception:
        pass
    return None

def encrypt_message_jwt(key, iv, plaintext):
    try:
        cipher = AES.new(key, AES.MODE_CBC, iv)
        padded_message = pad(plaintext, AES.block_size)
        return cipher.encrypt(padded_message)
    except Exception:
        return None

def parse_response(response_content):
    try:
        response_dict = {}
        lines = response_content.split("\n")
        for line in lines:
            if ":" in line:
                key, value = line.split(":", 1)
                response_dict[key.strip()] = value.strip().strip('"')
        return response_dict
    except Exception:
        return {}

def process_token(uid, password):
    try:
        token_data = get_token(password, uid)
        if not token_data or 'open_id' not in token_data or 'access_token' not in token_data:
            return {"error": "UID/Pass Invalid"}

        # بناء البيانات الكاملة
        game_data = my_pb2.GameData()
        game_data.timestamp = "2024-12-05 18:15:32"
        game_data.game_name = "free fire"
        game_data.game_version = 1
        game_data.version_code = "1.108.3"
        game_data.os_info = "Android OS 9 / API-28 (PI/rel.cjw.20220518.114133)"
        game_data.device_type = "Handheld"
        game_data.network_provider = "Verizon Wireless"
        game_data.connection_type = "WIFI"
        game_data.screen_width = 1280
        game_data.screen_height = 960
        game_data.dpi = "240"
        game_data.cpu_info = "ARMv7 VFPv3 NEON VMH | 2400 | 4"
        game_data.total_ram = 5951
        game_data.gpu_name = "Adreno (TM) 640"
        game_data.gpu_version = "OpenGL ES 3.0"
        game_data.user_id = "Google|74b585a9-0268-4ad3-8f36-ef41d2e53610"
        game_data.ip_address = "172.190.111.97"
        game_data.language = "en"
        game_data.open_id = token_data['open_id']
        game_data.access_token = token_data['access_token']
        game_data.platform_type = 4
        game_data.device_form_factor = "Handheld"
        game_data.device_model = "Asus ASUS_I005DA"
        game_data.field_60 = 32968
        game_data.field_61 = 29815
        game_data.field_62 = 2479
        game_data.field_63 = 914
        game_data.field_64 = 31213
        game_data.field_65 = 32968
        game_data.field_66 = 31213
        game_data.field_67 = 32968
        game_data.field_70 = 4
        game_data.field_73 = 2
        game_data.library_path = "/data/app/com.dts.freefireth-QPvBnTUhYWE-7DMZSOGdmA==/lib/arm"
        game_data.field_76 = 1
        game_data.apk_info = "5b892aaabd688e571f688053118a162b|/data/app/com.dts.freefireth-QPvBnTUhYWE-7DMZSOGdmA==/base.apk"
        game_data.field_78 = 6
        game_data.field_79 = 1
        game_data.os_architecture = "32"
        game_data.build_number = "2019117877"
        game_data.field_85 = 1
        game_data.graphics_backend = "OpenGLES2"
        game_data.max_texture_units = 16383
        game_data.rendering_api = 4
        game_data.encoded_field_89 = "\u0017T\u0011\u0017\u0002\b\u000eUMQ\bEZ\u0003@ZK;Z\u0002\u000eV\ri[QVi\u0003\ro\t\u0007e"
        game_data.field_92 = 9204
        game_data.marketplace = "3rd_party"
        game_data.encryption_key = "KqsHT2B4It60T/65PGR5PXwFxQkVjGNi+IMCK3CFBCBfrNpSUA1dZnjaT3HcYchlIFFL1ZJOg0cnulKCPGD3C3h1eFQ="
        game_data.total_storage = 111107
        game_data.field_97 = 1
        game_data.field_98 = 1
        game_data.field_99 = "4"
        game_data.field_100 = "4"

        serialized_data = game_data.SerializeToString()
        encrypted_data = encrypt_message_jwt(AES_KEY, AES_IV, serialized_data)
        if not encrypted_data: return {"error": "Encrypt Error"}

        hex_encrypted_data = binascii.hexlify(encrypted_data).decode('utf-8')
        url = "https://loginbp.ggblueshark.com/MajorLogin"
        headers = {
            'User-Agent': agent_rotator.get_next(),
            'Content-Type': "application/octet-stream",
            'X-Unity-Version': "2018.4.11f1",
            'X-GA': "v1 1",
            'ReleaseVersion': "OB52"
        }
        
        # 3 محاولات مع توقف قصير
        for attempt in range(3):
            try:
                response = requests.post(url, data=bytes.fromhex(hex_encrypted_data), headers=headers, verify=False, timeout=8)
                if response.status_code == 200:
                    example_msg = output_pb2.Garena_420()
                    example_msg.ParseFromString(response.content)
                    response_dict = parse_response(str(example_msg))
                    return {"token": response_dict.get("token", "N/A")}
                else:
                    if attempt < 2: time.sleep(1)
            except Exception:
                if attempt < 2: time.sleep(1)
        return {"error": "Failed Final Step"}
    except Exception as e:
        return {"error": str(e)}

@app.route('/GeneRate-Jwt', methods=['GET'])
def get_responses():
    try:
        uid = request.args.get('Uid')
        password = request.args.get('Pw')

        if not uid or not password:
            return "Usage: /GeneRate-Jwt?Uid=&Pw=", 400, {'Content-Type': 'text/plain'}

        time.sleep(0.5) # حماية بسيطة
        response = process_token(uid, password)

        if 'token' in response and response['token'] != "N/A":
            account_key = f"{uid}:{password}"
            if account_key not in processed_accounts:
                processed_accounts.add(account_key)
                used_accounts[account_key] = {
                    "uid": uid,
                    "password": password,
                    "timestamp": datetime.now()
                }
            return response['token'], 200, {'Content-Type': 'text/plain'}

        return response.get('error', 'Unknown Error'), 400, {'Content-Type': 'text/plain'}

    except Exception as e:
        return f"Server Error: {str(e)}", 500, {'Content-Type': 'text/plain'}

@app.route('/used-accounts', methods=['GET'])
def get_used_accounts():
    try:
        api_key = request.args.get('api_key')
        if not api_key: return jsonify({"error": "Missing API Key"}), 400

        VALID_KEY = os.environ.get('USED_ACCOUNTS_API_KEY', 'x7f9k3mPqWvT2jL5nYhR8tG4zB1cX6wQeA2dF3vJ8mK9pL4rT5yU0iO2sD7')
        if api_key != VALID_KEY:
            return jsonify({"error": "Invalid API Key"}), 401

        accounts_list = [{"uid": data["uid"], "password": data["password"]} for data in used_accounts.values()]
        return jsonify(accounts_list), 200
    except Exception as e:
        return jsonify({"error": f"Server Error: {str(e)}"}), 500

if __name__ == '__main__':
    # لتشغيل السيرفر بأقصى أداء، استخدم الأمر:
    # gunicorn -w 4 -b 0.0.0.0:5003 index:app
    app.run(host='0.0.0.0', port=5003, debug=False)
