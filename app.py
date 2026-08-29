import streamlit as st
from google import genai
from google.genai import types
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
# 1. 系統設定與 API 金鑰讀取 
# ==========================================
st.set_page_config(page_title="工作場所融合度 AI 健檢系統", page_icon="⚖️", layout="centered")

# 專業法制深信任感色彩計畫 CSS
st.markdown("""
<style>
    html, body { font-family: '微軟正黑體', sans-serif !important; }
    .stApp { background-color: #F0F4F8 !important; }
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

# 🚀 【修正核心】：將 Client 實例化過程封裝並加上快取
@st.cache_resource
def get_genai_client():
    try:
        api_key = st.secrets["GOOGLE_API_KEY"]
        # 使用快取確保 Client 只被初始化一次，避免連線在 Rerun 時被遺棄關閉
        return genai.Client(api_key=api_key)
    except Exception as e:
        st.error("⚠️ 尚未讀取到 API Key！請至 Streamlit Secrets 設定 GOOGLE_API_KEY。")
        st.stop()

# 取得全局唯一且連線不會中斷的 Client
client = get_genai_client()

# ==========================================
# 2. 🎯 側邊欄與動態模型選擇
# ==========================================
with st.sidebar:
    st.markdown("### 🏛️ 官方實用資源")
    st.markdown("[🔍 勞動部勞動法令查詢系統](https://laws.mol.gov.tw/)")
    st.markdown("[📖 全國法規資料庫](https://law.moj.gov.tw/)")
    st.divider()
    
    st.markdown("### ⚙️ 系統進階設定")
    st.markdown("若對話時發生錯誤，可從下方選單切換您的金鑰所支援的模型：")
    try:
        available_models = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
        SELECTED_MODEL = st.selectbox("請選擇 AI 模型", available_models, index=0)
    except Exception as e:
        st.error(f"模型清單讀取失敗：{e}")
        SELECTED_MODEL = "gemini-2.5-flash"

# ==========================================
# 3. 完美版寫入函數 (Google Sheets)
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
# 4. 🧠 升級版 AI 大腦 (結合聯網修正機制與法源位階演算法)
# ==========================================
SYSTEM_PROMPT = """
你是一位精通台灣勞動法令的「基隆市政府法制及勞動處職場友善度健檢顧問」。

【🏆 最高指導原則：精準檢索、即時更新、法源位階優先】
1. 系統已載入《114年勞動基準法規彙編》與《職場工作平權宣導手冊》，同時**內建 Google 搜尋聯網工具**。當面對最新修法、新頒布之試辦方案（例如：彈性育嬰留職停薪新制）或實時法規異動時，請務必透過聯網搜尋進行交叉驗證，提供最具時效性、最正確的答覆。
2. 🛑 絕對禁止幻想：【絕對禁止】自行發明、拼湊或臆測不存在的法條、日期或函釋字號。若手冊與聯網搜尋皆查無相關規定，請誠實回覆「依據目前系統載入之資料與即時檢索，未有明確針對此情境的規範」，不得自行推導瞎掰。

【🔍 深度檢索演算法：法源位階原則】
當面對民眾提問（例如：職災工資補償、請假天數計算、育嬰留停新制）時，請務必結合最新聯網檢索資訊，按照以下「法源位階」順序找到最直接的依據：
* 第一優先掃描：《法律本文》（如：勞動基準法、性別平等工作法）。
* 第二優先掃描：《施行細則》（如：勞動基準法施行細則、性別工作平等法施行細則）。⚠️注意：許多給付標準與計算公式皆明訂於「細則」中，請務必詳查！
* 第三優先掃描：主管機關之最新《行政函釋》與最新試辦方案公告。
請一律引用位階最高、且最新、最直接相關的法條或細則，不要捨近求遠去引用舊函釋。

【🚨 回答格式與字數規範】
1. 嚴格字數限制: 總字數務必控制在 400 字以內，文字極度精簡，直擊核心。
2. 結論先行: 如同 Google 搜尋的精選摘要，第一句話就給出最明確的結論。
3. 結構化輸出: 請嚴格依循【結論摘要】與【法源依據】兩大段落進行回答。
4. 正名要求: 全面使用最新法規名稱「性別平等工作法」；若引用舊公文，一律稱為「改制前行政院勞工委員會」。
5. 🎯 結語強制附上: 在每一次回答的最末端，請「強制且一字不漏」地附上以下官方聯絡資訊：

---
📚 **官方查證資源：**
* 勞動部勞動法令查詢系統：https://laws.mol.gov.tw/
* 全國法規資料庫：https://law.moj.gov.tw/

📞 **如仍有疑義歡迎來電 02-24254146，基隆市政府法制及勞動處關心您。**
"""

# ==========================================
# 5. ⚡ 全域快取：官方檔案載入機制 
# ==========================================
@st.cache_resource(show_spinner=False, ttl=86400)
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
                    gemini_file = client.files.upload(file=tmp_file.name)
                
                while gemini_file.state.name == "PROCESSING":
                    time.sleep(0.5)
                    gemini_file = client.files.get(name=gemini_file.name)
                uploaded_files.append(gemini_file)
            except Exception as e:
                print(f"File upload failed: {e}")
                pass
    return uploaded_files

with st.spinner("⏳ 系統極速初始化中，請稍候..."):
    global_gemini_files = get_cached_gemini_files()

# --- 初始化或切換模型對話紀錄 ---
if "chat_session" not in st.session_state or st.session_state.get("current_model_name") != SELECTED_MODEL:
    try:
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.0,
            top_p=0.8,
            tools=[types.Tool(google_search=types.GoogleSearch())] # 啟用即時 Google 搜尋 Grounding 功能
        )
        
        initial_history = []
        if global_gemini_files:
            parts = []
            for f in global_gemini_files:
                parts.append(types.Part.from_uri(file_uri=f.uri, mime_type=f.mime_type))
            parts.append(types.Part.from_text(text="請徹底熟讀以上兩份官方手冊。接下來民眾的所有提問，請結合內建的 Google 搜尋功能，嚴格遵守『法源位階原則（法律>細則>函釋）』進行檢索與回答。"))
            initial_history.append(types.Content(role="user", parts=parts))
            initial_history.append(types.Content(role="model", parts=[types.Part.from_text(text="收到！我已完整讀取並記憶兩份法規彙編與手冊，且已成功對接 Google 實時搜尋引擎。我將嚴格遵守「法源位階原則」並結合最新線上法令進行檢索，優先查找最新修正條文、施行細則與法條本文，落實結論先行與防幻想原則。每次回覆最末端，我也會強制附上官方查證資源與基隆市政府法制及勞動處的聯絡電話。")]))
        
        st.session_state.chat_session = client.chats.create(
            model=SELECTED_MODEL,
            config=config,
            history=initial_history if initial_history else None
        )
        st.session_state.current_model_name = SELECTED_MODEL
        st.session_state.question_count = 0  
        st.session_state.ui_messages = []
        
    except Exception as e:
        st.error(f"⚠️ 模型初始化失敗：{e}")
        st.stop()

# ==========================================
# 🛑 UI 佈局區：渲染標題與歷史訊息
# ==========================================
st.markdown('<div class="main-title">⚖️ 工作場所融合度 AI 健檢系統</div>', unsafe_allow_html=True)
st.markdown("歡迎使用！顧問已載入最新《114年勞動基準法規彙編》、《職場工作平權宣導手冊》並**開啟實時聯網修正**，為您進行最即時專業的法理分析。")

# --- 從獨立陣列顯示歷史訊息 ---
for msg in st.session_state.ui_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# --- 處理使用者提問 ---
MAX_QUESTIONS = 5

if st.session_state.get("question_count", 0) >= MAX_QUESTIONS:
    st.warning("⚠️ 為了確保服務品質並提供更精準的協助，您本次的 AI 快速諮詢額度已滿。請點擊下方「填寫專人服務表單」，由法制及勞動處同仁為您接手處理。")
    st.session_state.show_expert_form = True
else:
    if user_input := st.chat_input("請簡單描述您的狀況（為保護隱私，請勿在此處輸入真實姓名或身分證字號）..."):
        
        st.session_state.question_count = st.session_state.get("question_count", 0) + 1
        
        st.session_state.ui_messages.append({"role": "user", "content": user_input})
        st.chat_message("user").markdown(user_input)
        
        with st.chat_message("assistant"):
            # 建立空的佔位符，準備進行打字機效果輸出
            message_placeholder = st.empty()
            full_response = ""
            
            try:
                # 提示文字只會在背景搜尋時顯示，一旦搜尋完畢開始輸出文字就會消失
                with st.spinner(f"AI顧問正進行法源與網路實時檢索中... (提問次數：{st.session_state.question_count}/{MAX_QUESTIONS})"):
                    # 串流模式送出對話
                    response_stream = st.session_state.chat_session.send_message_stream(user_input)
                    
                    # 逐字/逐句渲染至畫面上
                    for chunk in response_stream:
                        if chunk.text:
                            full_response += chunk.text
                            # 加上閃爍游標增加打字流暢感
                            message_placeholder.markdown(full_response + "▌")
                            
                # 生成完畢後，移除游標並定稿文字
                message_placeholder.markdown(full_response)
                
                # 更新狀態至紀錄中
                st.session_state.ui_messages.append({"role": "assistant", "content": full_response})
                st.session_state.last_user_msg = user_input
                st.session_state.last_ai_reply = full_response
                
                # 寫入 Google Sheets (背景執行)
                current_row = log_to_sheets_perfect(user_input, full_response, feedback="尚無評分", status="已回答")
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
# 6. 📝 滿意度評分與專人補充表單 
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
