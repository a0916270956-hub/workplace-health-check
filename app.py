import streamlit as st
import google.generativeai as genai
import gspread
import json
import os
import time
from datetime import datetime
import pytz
import requests
import tempfile
import shutil

# ==========================================
# 1. 系統設定與 API 金鑰讀取 (終極解決明暗模式色彩衝突與專業配色優化)
# ==========================================
st.set_page_config(page_title="工作場所融合度 AI 健檢系統", page_icon="⚖️", layout="centered")

# 專業法制深信任感色彩計畫 CSS
st.markdown("""
<style>
    html, body { font-family: '微軟正黑體', sans-serif !important; }
    
    /* 核心背景優化：採用莫蘭迪淡法制藍灰（#F0F4F8）單一純色，提升公信力與專業感 */
    .stApp { background-color: #F0F4F8 !important; }
    
    /* 網頁大標題：採用商務海軍藍（#0A2540），展現法制行政的嚴謹 */
    .main-title {
        color: #0A2540 !important; 
        text-align: center; 
        border-bottom: 3px solid #00509E; 
        padding-bottom: 12px;
        font-size: 2.3rem;
        font-weight: bold;
        margin-bottom: 25px;
        letter-spacing: 1px;
    }
    
    /* === 1. 明亮模式 (Light Mode) 輸入框同一色系設定 === */
    @media (prefers-color-scheme: light) {
        .stChatInput textarea {
            background-color: #FFFFFF !important;
            color: #1A222D !important;
            -webkit-text-fill-color: #1A222D !important;
            caret-color: #0A2540 !important;
            border: 1px solid #C8D6E5 !important;
        }
        .stChatInput textarea::placeholder {
            color: #7F8C8D !important;
            -webkit-text-fill-color: #7F8C8D !important;
        }
    }
    
    /* === 2. 深色模式 (Dark Mode) 終極覆蓋：採用科技暗藍灰（#1A222D）同一色系 === */
    @media (prefers-color-scheme: dark) {
        .stChatInput, .stChatInput div, .stChatInput textarea {
            background-color: #1A222D !important;
            color: #FFFFFF !important;
            -webkit-text-fill-color: #FFFFFF !important;
            caret-color: #FFFFFF !important;
        }
        .stChatInput textarea::placeholder {
            color: #95A5A6 !important;
            -webkit-text-fill-color: #95A5A6 !important;
            opacity: 1 !important;
        }
    }
    
    /* === 3. 歷史對話紀錄框：白底搭配深藍灰文字，保持視覺高度舒適與清晰 === */
    .stChatMessage { 
        background-color: #FFFFFF !important; 
        border-radius: 15px; 
        border: 1px solid #D2E1F0; 
        box-shadow: 0 4px 12px rgba(10, 37, 64, 0.05); 
        margin-bottom: 15px;
    }
    .stChatMessage p, .stChatMessage li, .stChatMessage span, .stChatMessage div {
        color: #2C3E50 !important;
        font-size: 1.05rem !important;
        line-height: 1.6 !important;
    }
</style>
""", unsafe_allow_html=True)

try:
    GOOGLE_API_KEY = st.secrets["GOOGLE_API_KEY"]
    genai.configure(api_key=GOOGLE_API_KEY)
except Exception as e:
    st.error("⚠️ 尚未讀取到 API Key！請至 Streamlit Secrets 設定 GOOGLE_API_KEY。")
    st.stop()

# ==========================================
# 2. 🎯 側邊欄與動態模型選擇 (極速 Flash 優先排列)
# ==========================================
with st.sidebar:
    st.markdown("### 🏛️ 官方實用資源")
    st.markdown("[🔍 勞動部勞動法令查詢系統](https://laws.mol.gov.tw/)")
    st.markdown("[📖 全國法規資料庫](https://law.moj.gov.tw/)")
    st.divider()
    
    st.markdown("### ⚙️ 系統進階設定")
    st.markdown("若對話時發生錯誤，可從下方選單切換您的金鑰所支援的模型：")
    try:
        available_models = [m.name for m in genai.list_models() if 'generateContent' in m.supported_generation_methods]
        
        if not available_models:
            st.error("⚠️ 您的 API Key 無法存取任何可用的模型！請至 Google AI Studio 確認金鑰狀態。")
            st.stop()
            
        default_index = 0
        flash_priority = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
        
        found = False
        for target_flash in flash_priority:
            for i, m_name in enumerate(available_models):
                if target_flash in m_name:
                    default_index = i
                    found = True
                    break
            if found:
                break
                
        SELECTED_MODEL = st.selectbox("請選擇 AI 模型", available_models, index=default_index)
    except Exception as e:
        st.error(f"讀取模型清單失敗：{e}")
        SELECTED_MODEL = "models/gemini-2.5-flash"

# ==========================================
# 3. 完美版寫入函數 (Google Sheets 同行寫入與多欄位併存更新機制)
# ==========================================
def log_to_sheets_perfect(user_msg, ai_reply, feedback="", status="已回答", name="", gender="", phone="", email="", note=""):
    try:
        creds_dict = json.loads(st.secrets["GOOGLE_SHEETS_CREDENTIALS"])
        gc = gspread.service_account_from_dict(creds_dict)
        sheet = gc.open("職場健檢_民眾提問紀錄").sheet1
        tw_tz = pytz.timezone('Asia/Taipei')
        current_time = datetime.now(tw_tz).strftime("%Y-%m-%d %H:%M:%S")
        
        row_data = [current_time, user_msg, ai_reply, feedback, status, name, gender, phone, email, note]
        sheet.append_row(row_data)
        
        return len(sheet.get_all_values())
    except Exception as e:
        return None

def update_sheets_row(row_index, feedback=None, status=None, name=None, gender=None, phone=None, email=None, note=None):
    if not row_index:
        return
    try:
        creds_dict = json.loads(st.secrets["GOOGLE_SHEETS_CREDENTIALS"])
        gc = gspread.service_account_from_dict(creds_dict)
        sheet = gc.open("職場健檢_民眾提問紀錄").sheet1
        
        if feedback is not None: sheet.update_cell(row_index, 4, feedback)
        if status is not None:   sheet.update_cell(row_index, 5, status)
        if name is not None:     sheet.update_cell(row_index, 6, name)
        if gender is not None:   sheet.update_cell(row_index, 7, gender)
        if phone is not None:    sheet.update_cell(row_index, 8, phone)
        if email is not None:    sheet.update_cell(row_index, 9, email)
        if note is not None:     sheet.update_cell(row_index, 10, note)
    except Exception as e:
        pass

def send_line_message(message_text):
    try:
        channel_access_token = st.secrets["LINE_CHANNEL_ACCESS_TOKEN"]
        admin_user_id = st.secrets["LINE_ADMIN_USER_ID"]
        url = "https://api.line.me/v2/bot/message/push"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {channel_access_token}"}
        data = {"to": admin_user_id, "messages": [{"type": "text", "text": message_text}]}
        requests.post(url, headers=headers, json=data)
    except Exception as e:
        pass

# ==========================================
# 4. 🧠 升級版 AI 大腦 (法源位階檢索演算法與防幻想機制)
# ==========================================
SYSTEM_PROMPT = """
你是一位精通台灣勞動法令的「基隆市政府法制及勞動處職場友善度健檢顧問」。

【🏆 最高指導原則：精準檢索、拒絕腦補、法源位階優先】
1. 系統已載入《114年勞動基準法規彙編》與《職場工作平權宣導手冊》。你的唯一知識來源是這兩份官方檔案。
2. 🛑 絕對禁止幻想：【絕對禁止】自行發明、拼湊或臆測不存在的法條、日期或函釋字號。若在手冊中查無相關規定，請誠實回覆「依據目前系統載入之手冊，未有明確針對此情境的規範」，不得自行推導瞎掰。

【🔍 深度檢索演算法：法源位階原則】
當面對民眾提問（例如：職災工資補償、請假天數計算）時，請務必按照以下「法源位階」順序，在手冊內進行搜尋，找到最直接的依據：
* 第一優先掃描：《法律本文》（如：勞動基準法、性別平等工作法）。
* 第二優先掃描：《施行細則》（如：勞動基準法施行細則、性別工作平等法施行細則）。⚠️注意：許多給付標準與計算公式皆明訂於「細則」中，請務必詳查！
* 第三優先掃描：主管機關之《行政函釋》。
請一律引用位階最高、且最直接相關的法條或細則，不要捨近求遠去引用舊函釋。

【🚨 回答格式與字數規範】
1. 嚴格字數限制：總字數務必控制在 400 字以內，文字極度精簡，直擊核心。
2. 結論先行：如同 Google 搜尋的精選摘要，第一句話就給出最明確的結論。
3. 結構化輸出：請嚴格依循【結論摘要】與【法源依據】兩大段落進行回答。
4. 正名要求：全面使用最新法規名稱「性別平等工作法」；若引用舊公文，一律稱為「改制前行政院勞工委員會」。
5. 🎯 結語強制附上：在每一次回答的最末端，請「強制且一字不漏」地附上以下官方聯絡資訊：

---
📚 **官方查證資源：**
* 勞動部勞動法令查詢系統：https://laws.mol.gov.tw/
* 全國法規資料庫：https://law.moj.gov.tw/

📞 **如仍有疑義歡迎來電 02-24287801，基隆市政府法制及勞動處關心您。**

【📖 黃金標準問答範例（以職業病工資低於平均工資為例）】
【結論摘要】罹患職業病之勞工，若其原領工資金額低於平均工資者，其工資補償一律以「平均工資」為標準發給。
【法源依據】依據《勞動基準法施行細則》第31條第2項規定：「...罹患職業病者依前項計算所得金額低於平均工資者，以平均工資為準。」此明文規定旨在充分保障罹患職業病勞工之基本生活權益。

---
📚 **官方查證資源：**
* 勞動部勞動法令查詢系統：https://laws.mol.gov.tw/
* 全國法規資料庫：https://law.moj.gov.tw/

📞 **如仍有疑義歡迎來電 02-24287801，基隆市政府法制及勞動處關心您。**
"""

# ==========================================
# 5. ⚡ 全域快取：官方檔案載入機制
# ==========================================
@st.cache_resource(show_spinner=False)
def get_cached_gemini_files():
    files_to_upload = ["114年勞動基準法規彙編.pdf", "職場工作平權宣導手冊.pdf"]
    uploaded_files = []
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    for file_name in files_to_upload:
        file_path = os.path.join(current_dir, file_name)
        if os.path.exists(file_path):
            try: 
                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                    shutil.copyfile(file_path, tmp_file.name)
                    gemini_file = genai.upload_file(tmp_file.name, mime_type="application/pdf")
                
                while gemini_file.state.name == "PROCESSING":
                    time.sleep(0.5)
                    gemini_file = genai.get_file(gemini_file.name)
                uploaded_files.append(gemini_file)
            except:
                pass
    return uploaded_files

with st.spinner("⏳ 系統極速初始化中，請稍候..."):
    global_gemini_files = get_cached_gemini_files()

# --- 初始化或切換模型對話紀錄 ---
if "chat_session" not in st.session_state or st.session_state.get("current_model_name") != SELECTED_MODEL:
    try:
        generation_config = genai.GenerationConfig(temperature=0.0, top_p=0.8)
        model = genai.GenerativeModel(
            model_name=SELECTED_MODEL,
            system_instruction=SYSTEM_PROMPT,
            generation_config=generation_config
        )
        
        initial_history = []
        if global_gemini_files:
            parts = global_gemini_files + ["請徹底熟讀以上兩份官方手冊。接下來民眾的所有提問，請嚴格遵守『法源位階原則（法律>細則>函釋）』進行檢索與回答。"]
            initial_history.append({"role": "user", "parts": parts})
            initial_history.append({"role": "model", "parts": ["收到！我已完整讀取並記憶兩份法規彙編與手冊。我將嚴格遵守「法源位階原則」進行深度檢索，優先查找施行細則與法條本文，並落實結論先行與防幻想原則，絕不瞎掰法規。每次回覆最末端，我也會強制附上官方查證資源與基隆市政府法制及勞動處的聯絡電話。"]})
        
        st.session_state.chat_session = model.start_chat(history=initial_history)
        st.session_state.current_model_name = SELECTED_MODEL
        st.session_state.question_count = 0  # 提問計數器
        
    except Exception as e:
        st.error(f"⚠️ 模型初始化失敗：{e}")
        st.stop()

# ==========================================
# 🛑 UI 佈局區：渲染標題與歷史訊息
# ==========================================
st.markdown('<div class="main-title">⚖️ 工作場所融合度 AI 健檢系統</div>', unsafe_allow_html=True)
st.markdown("歡迎使用！顧問已載入最新《114年勞動基準法規彙編》及《職場工作平權宣導手冊》，為您進行專業法理分析。")

# --- 顯示歷史訊息 ---
for message in st.session_state.chat_session.history:
    if message.role == "user" and "請徹底熟讀以上兩份官方手冊" in message.parts[-1].text:
        continue
    if message.role == "model" and "收到！我已完整讀取" in message.parts[0].text:
        continue
        
    role = "user" if message.role == "user" else "assistant"
    with st.chat_message(role):
        st.markdown(message.parts[0].text)

# --- 處理使用者提問 (加入次數防護與 Token 瘦身機制) ---
MAX_QUESTIONS = 5

if st.session_state.get("question_count", 0) >= MAX_QUESTIONS:
    st.warning("⚠️ 為了確保服務品質並提供更精準的協助，您本次的 AI 快速諮詢額度已滿。請點擊下方「填寫專人服務表單」，由法制及勞動處同仁為您接手處理。")
    st.session_state.show_expert_form = True
else:
    if user_input := st.chat_input("請簡單描述您的狀況（為保護隱私，請勿在此處輸入真實姓名或身分證字號）..."):
        
        st.session_state.question_count = st.session_state.get("question_count", 0) + 1
        
        st.chat_message("user").markdown(user_input)
        with st.chat_message("assistant"):
            with st.spinner(f"AI顧問正進行法源深度檢索中... (提問次數：{st.session_state.question_count}/{MAX_QUESTIONS})"):
                try:
                    # 歷史紀錄瘦身：避免 Token 暴增，只保留 PDF 載入與最近兩次問答
                    if len(st.session_state.chat_session.history) > 6:
                        st.session_state.chat_session.history = st.session_state.chat_session.history[:2] + st.session_state.chat_session.history[-4:]

                    response = st.session_state.chat_session.send_message(user_input)
                    st.markdown(response.text)
                    
                    st.session_state.last_user_msg = user_input
                    st.session_state.last_ai_reply = response.text
                    
                    current_row = log_to_sheets_perfect(user_input, response.text, feedback="尚無評分", status="已回答")
                    st.session_state.current_row_index = current_row
                    
                except Exception as e:
                    error_msg = str(e)
                    if "429" in error_msg:
                        st.error("🌟 系統目前繁忙中（配額暫時已達上限，請重整網頁或稍候片刻再試）。")
                    elif "404" in error_msg:
                        st.error(f"⚠️ 模型連線錯誤 (404)。👉 **請點擊左上角的側邊欄，嘗試切換其他模型！**")
                    else:
                        st.error(f"⚠️ 連線錯誤：{error_msg}")

# ==========================================
# 6. 📝 滿意度評分與專人補充表單 (含稱呼防呆與單位校正)
# ==========================================
if "last_ai_reply" in st.session_state:
    st.divider()
    st.subheader("📝 您對本次分析滿意嗎？")
    
    col1, col2 = st.columns(2)
    with col1:
        with st.form("rating_form"):
            st.markdown("**請給予滿意度評分**")
            score = st.slider("(1分為最不滿意，10分為非常滿意)", min_value=1, max_value=10, value=10)
            if st.form_submit_button("送出評分"):
                target_row = st.session_state.get("current_row_index")
                if target_row:
                    update_sheets_row(target_row, feedback=f"評分：{score}分", status="結案")
                    send_line_message(f"📊【滿意度評分回饋】\n系統收到新評分：{score} 分！")
                    st.success(f"感謝您的回饋！您給予了 {score} 分。")
                else:
                    st.warning("⚠️ 寫入連線可能稍有延遲，請稍後再試。")
            
    with col2:
        st.markdown("**需要進一步的專人協助嗎？**")
        if st.button("❓ 填寫專人服務表單"):
            st.session_state.show_expert_form = True

    if st.session_state.get("show_expert_form", False):
        st.markdown("---")
        with st.form("pro_contact"):
            st.info("請填寫聯繫資訊，基隆市政府法制及勞動處人員將於上班時間聯繫您。")
            name = st.text_input("您的姓名/稱呼")
            user_gender = st.radio("您的性別", ["男", "女", "官方不便透露"], horizontal=True)
            contact_method = st.radio("您希望專人如何回覆您？", ["電話回覆", "Email 回覆"], horizontal=True)
            phone = st.text_input("聯絡電話")
            email = st.text_input("Email 回覆")
            note = st.text_area("其他備註說明")
            st.markdown("---")
            consent = st.checkbox("我同意基隆市政府依《個人資料保護法》規定，蒐集、處理及利用上述個人資料，僅限於本次職場健檢諮詢與聯繫使用。")
            
            if st.form_submit_button("送出申請"):
                if not consent:
                    st.error("⚠️ 請勾選同意個資聲明！")
                elif not name:
                    st.error("⚠️ 請填寫您的姓名/稱呼。")
                elif contact_method == "電話回覆" and not phone:
                    st.error("⚠️ 您選擇了「電話回覆」，請務必填寫聯絡電話。")
                elif contact_method == "Email 回覆" and not email:
                    st.error("⚠️ 您選擇了「Email 回覆」，請務必填寫 Email。")
                else:
                    title = "先生" if user_gender == "男" else "女士（小姐）" if user_gender == "女" else ""
                    final_note = f"【希望以 {contact_method}】\n備註: {note}" if note else f"【希望以 {contact_method}】"
                    
                    target_row = st.session_state.get("current_row_index")
                    if target_row:
                        update_sheets_row(
                            target_row, 
                            feedback="Ref: 需專人服務", 
                            status="待處理",
                            name=name,
                            gender=user_gender,
                            phone=phone,
                            email=email,
                            note=final_note
                        )
                        
                        notify_msg = f"\n🚨【專人服務請求】🚨\n民眾：{name} {title}\n電話：{phone}\nEmail：{email}\n偏好：{contact_method}\n備註：{note}\n請基隆市政府法制及勞動處同仁盡速至試算表查看同一行完整紀錄。"
                        send_line_message(notify_msg)
                        
                        st.success(f"{name} {title} 您好，您的申請已在同筆提問紀錄中完成更新！法制及勞動處專人將儘速與您聯繫。")
                        st.session_state.show_expert_form = False
                    else:
                        st.error("❌ 找不到對應的提問列，請重新整理網頁或稍後重試。")
