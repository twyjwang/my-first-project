import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import fitz  # PyMuPDF
import re
from collections import Counter

# Set page config
st.set_page_config(
    page_title="Hermes 智庫儀表板 (Hermes Dashboard)",
    page_icon="🔮",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for gorgeous appearance
st.markdown("""
<style>
    .report-container {
        background-color: #f8f9fa;
        padding: 20px;
        border-radius: 10px;
        border-left: 5px solid #1f77b4;
        margin-bottom: 20px;
    }
    .dark .report-container {
        background-color: #1e1e1e;
        border-left: 5px solid #00bcff;
    }
    .metric-card {
        background-color: #ffffff;
        padding: 15px;
        border-radius: 8px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        border: 1px solid #eaeaea;
        text-align: center;
    }
    .section-header {
        font-size: 20px;
        font-weight: bold;
        color: #1f77b4;
        border-bottom: 2px solid #1f77b4;
        padding-bottom: 5px;
        margin-top: 20px;
        margin-bottom: 15px;
    }
</style>
""", unsafe_allow_html=True)

# Helper function to format stock code
def format_ticker(symbol):
    symbol = symbol.strip().upper()
    # If it is a pure number like 2330, append .TW for Taiwan stocks
    if symbol.isdigit():
        return f"{symbol}.TW"
    return symbol

# Sidebar
st.sidebar.title("🔮 Hermes 智庫儀表板")
st.sidebar.markdown("---")

app_mode = st.sidebar.selectbox(
    "請選擇功能模組",
    ["📈 股票分析系統", "📄 PDF 文本分析儀"]
)

st.sidebar.markdown("---")
st.sidebar.info("""
**關於本系統**
本儀表板採用原生雲端架構設計：
1. **股票分析**：整合 Yahoo Finance 提供實時數據，進行均線 (MA) 與量能分析。
2. **PDF 分析**：透過高效 PyMuPDF 引擎，快速擷取文字、計算關鍵字及分頁摘要。
""")

if app_mode == "📈 股票分析系統":
    st.title("📈 股票分析系統 (Taiwan & US Stocks)")
    st.markdown("本系統整合即時市場數據與多重移動平均線，為您生成決策導向的繁體中文分析報告。")

    # Inputs
    col1, col2 = st.columns([2, 1])
    with col1:
        stock_input = st.text_input("輸入股票代碼 (例: 2330, 2330.TW, AAPL)", "2330")
    with col2:
        period_days = st.selectbox("分析時間區間", ["1個月", "3個月", "6個月", "1年"], index=0)

    # Convert period selection
    period_map = {"1個月": "1mo", "3個月": "3mo", "6個月": "6mo", "1年": "1y"}
    yf_period = period_map[period_days]

    ticker_symbol = format_ticker(stock_input)
    
    with st.spinner(f"正在從 Yahoo Finance 獲取 {ticker_symbol} 的數據..."):
        try:
            ticker = yf.Ticker(ticker_symbol)
            # Fetch slightly more data than period to ensure MA calculations are valid for early dates
            hist = ticker.history(period="1y") if yf_period in ["6mo", "1y"] else ticker.history(period="3mo")
            info = ticker.info
            
            if hist.empty:
                st.error(f"找不到代碼「{ticker_symbol}」的股票數據，請檢查輸入是否正確。")
            else:
                # Calculate indicators on the full history first
                hist['MA5'] = hist['Close'].rolling(window=5).mean()
                hist['MA10'] = hist['Close'].rolling(window=10).mean()
                hist['MA20'] = hist['Close'].rolling(window=20).mean()
                
                # Calculate 14-day RSI
                delta = hist['Close'].diff()
                gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
                loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
                rs = gain / (loss + 1e-10)
                hist['RSI'] = 100 - (100 / (1 + rs))

                # Now slice to the desired period
                slice_map = {"1mo": 22, "3mo": 64, "6mo": 128, "1y": 252}
                display_df = hist.tail(slice_map[yf_period])

                # Get basic info
                stock_name = info.get('longName', info.get('shortName', ticker_symbol))
                currency = info.get('currency', 'TWD')

                # Metrics banner
                latest_row = display_df.iloc[-1]
                prev_row = display_df.iloc[-2] if len(display_df) > 1 else latest_row
                
                current_price = latest_row['Close']
                prev_price = prev_row['Close']
                price_change = current_price - prev_price
                price_change_pct = (price_change / prev_price) * 100

                st.subheader(f"📊 {stock_name} ({ticker_symbol}) 即時指標摘要")
                
                m1, m2, m3, m4 = st.columns(4)
                with m1:
                    st.metric(
                        label="最新收盤價",
                        value=f"{current_price:.2f} {currency}",
                        delta=f"{price_change:+.2f} ({price_change_pct:+.2f}%)"
                    )
                with m2:
                    st.metric(
                        label="本日成交量",
                        value=f"{latest_row['Volume']:,}"
                    )
                with m3:
                    st.metric(
                        label="本日最高 / 最低",
                        value=f"{latest_row['High']:.2f} / {latest_row['Low']:.2f}"
                    )
                with m4:
                    rsi_val = latest_row['RSI']
                    rsi_desc = "超買 (Overbought)" if rsi_val > 70 else ("超賣 (Oversold)" if rsi_val < 30 else "中性 (Neutral)")
                    st.metric(
                        label=f"14日 RSI 指標",
                        value=f"{rsi_val:.1f}%",
                        delta=rsi_desc,
                        delta_color="off" if 30 <= rsi_val <= 70 else "normal"
                    )

                # Plotly Chart
                is_taiwan = ticker_symbol.endswith('.TW') or ticker_symbol.endswith('.TWO')
                up_color = 'red' if is_taiwan else 'green'
                down_color = 'green' if is_taiwan else 'red'

                fig = make_subplots(
                    rows=2, cols=1, 
                    shared_xaxes=True, 
                    vertical_spacing=0.05, 
                    row_heights=[0.7, 0.3]
                )

                # Candlestick
                fig.add_trace(go.Candlestick(
                    x=display_df.index,
                    open=display_df['Open'],
                    high=display_df['High'],
                    low=display_df['Low'],
                    close=display_df['Close'],
                    name="K線",
                    increasing_line_color=up_color,
                    decreasing_line_color=down_color,
                    increasing_fillcolor=up_color,
                    decreasing_fillcolor=down_color
                ), row=1, col=1)

                # MA lines
                fig.add_trace(go.Scatter(x=display_df.index, y=display_df['MA5'], name="MA5 (週線)", line=dict(color='orange', width=1.5)), row=1, col=1)
                fig.add_trace(go.Scatter(x=display_df.index, y=display_df['MA10'], name="MA10 (雙週線)", line=dict(color='dodgerblue', width=1.5)), row=1, col=1)
                fig.add_trace(go.Scatter(x=display_df.index, y=display_df['MA20'], name="MA20 (月線)", line=dict(color='magenta', width=1.5)), row=1, col=1)

                # Volume bar
                colors = [up_color if display_df['Close'].iloc[i] >= display_df['Open'].iloc[i] else down_color for i in range(len(display_df))]
                fig.add_trace(go.Bar(
                    x=display_df.index,
                    y=display_df['Volume'],
                    name="成交量",
                    marker_color=colors,
                    opacity=0.7
                ), row=2, col=1)

                fig.update_layout(
                    title=f"{stock_name} ({ticker_symbol}) K線與成交量圖 ({period_days})",
                    yaxis_title="價格",
                    yaxis2_title="成交量",
                    xaxis_rangeslider_visible=False,
                    height=600,
                    margin=dict(l=50, r=50, t=50, b=50),
                    hovermode='x unified',
                    template='plotly_white'
                )
                
                st.plotly_chart(fig, use_container_width=True)

                # Report Generation Logic
                st.markdown('<div class="section-header">🔮 決策導向專家分析報告 (Traditional Chinese Report)</div>', unsafe_allow_html=True)
                
                # Analyze conditions
                ma5_val = latest_row['MA5']
                ma10_val = latest_row['MA10']
                ma20_val = latest_row['MA20']
                
                # Trend interpretation
                if current_price > ma5_val and ma5_val > ma10_val and ma10_val > ma20_val:
                    trend_status = "股價處於強勢多頭排列，所有短期與中期均線皆在下方形成有力支撐，顯示買盤力道強勁且持續性高。"
                    action_advice = "建議逢低分批布局，或建立 20% - 30% 觀察倉。若股價回測 MA5 或 MA10 守穩，可視為理想的加碼買點。"
                    stop_loss_price = ma20_val * 0.97
                    target_price = current_price * 1.10
                elif current_price < ma5_val and current_price < ma10_val and current_price < ma20_val:
                    trend_status = "股價處於空頭排列，已跌破所有主要均線，且均線呈現下彎態勢，市場信心渙散，賣壓沉重。"
                    action_advice = "短線走勢極為疲弱，建議持股者先行逢彈減碼，未持股者切勿盲目搶反彈。應暫時觀望，等待價格於月線下方築底止穩。"
                    stop_loss_price = current_price * 0.95
                    target_price = ma20_val
                elif current_price > ma20_val and current_price < ma5_val:
                    trend_status = "股價短線呈現拉回整理，但仍守在月線 (MA20) 之上，屬於多頭格局中的良性修正，正處於區間震盪築底階段。"
                    action_advice = "短線可進行區間操作。建議在月線支撐附近分批承接，若跌破月線則應嚴格執行停損。短線獲利目標設定在季線或前高阻力區。"
                    stop_loss_price = ma20_val * 0.98
                    target_price = ma5_val * 1.05
                else:
                    trend_status = "股價呈現均線糾纏、多空拉鋸狀態。MA5、MA10 與 MA20 相互交織，顯示市場正處於方向選擇的前夕，觀望氣氛濃厚。"
                    action_advice = "此時不宜過度追高或殺低。建議採取觀望策略，待股價出現明顯的突破訊號（例如帶量突破上檔壓力或跌破下檔支撐）後，再順勢進行倉位調整。"
                    stop_loss_price = min(ma5_val, ma10_val, ma20_val) * 0.96
                    target_price = max(ma5_val, ma10_val, ma20_val) * 1.06

                # Volume analysis
                avg_vol = display_df['Volume'].mean()
                vol_change_desc = ""
                if latest_row['Volume'] > avg_vol * 1.2:
                    vol_change_desc = "本日成交量顯著放大，超過月平均成交量 20% 以上，顯示有大資金或法人進場佈局，屬於「量增價行」或「量增整理」的轉折關鍵點。"
                elif latest_row['Volume'] < avg_vol * 0.8:
                    vol_change_desc = "本日成交量明顯萎縮，低於平均水位 20% 以上，顯示市場觀望情緒濃厚，追價意願不足，短期動能暫時熄火。"
                else:
                    vol_change_desc = "本日成交量維持在常態均值附近，籌碼換手正常，行情仍維持原有軌道運行，無異常出量或窒息量之現象。"

                # Output report HTML
                st.markdown(f"""
                <div class="report-container">
                    <h3 style="color:#2c3e50; margin-top:0;">📋 專業投資研究報告 — {stock_name} ({ticker_symbol})</h3>
                    <p style="color:#7f8c8d; font-size:12px;">報告生成時間：2026年6月 | 數據源：Yahoo Finance</p>
                    
                    <h4 style="color:#2980b9; margin-bottom:5px;">[今日盤勢]</h4>
                    <p style="line-height:1.6; text-align:justify;">
                        {stock_name} 今日開在 {latest_row['Open']:.2f} 元，盤中最高觸及 {latest_row['High']:.2f} 元，最低回測 {latest_row['Low']:.2f} 元，最終收在 {latest_row['Close']:.2f} 元，
                        單日震幅約為 {((latest_row['High'] - latest_row['Low'])/prev_row['Close']*100):.2f}%。
                        {vol_change_desc}
                    </p>
                    
                    <h4 style="color:#2980b9; margin-bottom:5px;">[指標技術分析]</h4>
                    <ul style="line-height:1.6; padding-left:20px;">
                        <li><strong>均線狀態：</strong> 
                            MA5（週線）為 <strong>{ma5_val:.2f}</strong> 元，
                            MA10（雙週線）為 <strong>{ma10_val:.2f}</strong> 元，
                            MA20（月線）為 <strong>{ma20_val:.2f}</strong> 元。
                            目前的技術形態解讀：{trend_status}
                        </li>
                        <li><strong>RSI 強弱指標：</strong>
                            最新 14 日 RSI 為 <strong>{rsi_val:.1f}%</strong>。
                            RSI 目前處於 {rsi_desc} 區間，
                            {"這暗示短期價格可能面臨過熱回檔風險，不建議盲目追高。" if rsi_val > 70 else ("這代表短期價格已被過度殺低，下行空間有限，隨時可能迎來技術性反彈。" if rsi_val < 30 else "目前多空力道平衡，無極端偏頗現象，適合順勢交易。")}
                        </li>
                    </ul>
                    
                    <h4 style="color:#2980b9; margin-bottom:5px;">[執行建議]</h4>
                    <p style="line-height:1.6; text-align:justify;">
                        <strong>投資策略指引：</strong> {action_advice}<br>
                        <strong>推薦執行計畫與位階：</strong>
                    </p>
                    <table style="width:100%; border-collapse:collapse; margin-top:10px;">
                        <tr style="background-color:#eef2f7;">
                            <th style="padding:8px; border:1px solid #ddd; text-align:center;">操作方向</th>
                            <th style="padding:8px; border:1px solid #ddd; text-align:center;">參考進場點</th>
                            <th style="padding:8px; border:1px solid #ddd; text-align:center;">預期目標價</th>
                            <th style="padding:8px; border:1px solid #ddd; text-align:center;">嚴格停損價</th>
                        </tr>
                        <tr>
                            <td style="padding:8px; border:1px solid #ddd; text-align:center; font-weight:bold; color:{'#c0392b' if '減碼' in action_advice or '觀望' in action_advice else '#27ae60'};">
                                {'區觀望 / 減碼' if '觀望' in action_advice or '減碼' in action_advice else '分批佈局 / 買進'}
                            </td>
                            <td style="padding:8px; border:1px solid #ddd; text-align:center;">{current_price * 0.99:.2f} 元附近</td>
                            <td style="padding:8px; border:1px solid #ddd; text-align:center; font-weight:bold; color:#2980b9;">{target_price:.2f} 元</td>
                            <td style="padding:8px; border:1px solid #ddd; text-align:center; font-weight:bold; color:#c0392b;">{stop_loss_price:.2f} 元</td>
                        </tr>
                    </table>
                </div>
                """, unsafe_allow_html=True)

        except Exception as e:
            st.error(f"分析數據時發生錯誤: {str(e)}")
            st.info("提示: 請確認輸入之代號是否符合 yfinance 格式，例如台股 2330.TW, 3231.TW 或美股 AAPL, TSLA 等。")

elif app_mode == "📄 PDF 文本分析儀":
    st.title("📄 PDF 文本分析儀 (PDF Text Intelligence Analyzer)")
    st.markdown("上傳您的 PDF 報告，我們將利用 PyMuPDF 引擎迅速為您擷取核心段落、計算關鍵字權重，並呈現核心摘要。")

    uploaded_file = st.file_uploader("請選擇並上傳 PDF 檔案", type=["pdf"])

    if uploaded_file is not None:
        with st.spinner("正在解析 PDF 檔案，請稍候..."):
            try:
                # Read with PyMuPDF
                file_bytes = uploaded_file.read()
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                
                total_pages = len(doc)
                
                # Extract text page by page
                full_text = ""
                pages_text = []
                for idx, page in enumerate(doc):
                    page_text = page.get_text()
                    full_text += page_text + "\n"
                    pages_text.append((idx + 1, page_text))
                
                char_count = len(full_text)
                word_count = len(full_text.split())

                st.subheader("📊 檔案基本數據摘要")
                p1, p2, p3 = st.columns(3)
                with p1:
                    st.metric("總頁數", f"{total_pages} 頁")
                with p2:
                    st.metric("總字元數 (Characters)", f"{char_count:,} 字")
                with p3:
                    st.metric("總單字數 (Words)", f"{word_count:,} 個")

                # Keyword Analysis
                st.markdown('<div class="section-header">🔍 高頻關鍵字詞分析</div>', unsafe_allow_html=True)
                
                # Extract English words and Chinese bigrams/trigrams
                eng_words = re.findall(r'\b[a-zA-Z]{4,}\b', full_text)
                eng_words = [w.lower() for w in eng_words if w.lower() not in ['this', 'that', 'with', 'from', 'have', 'your', 'about', 'their', 'there']]
                
                chinese_chars = re.findall(r'[\u4e00-\u9fff]+', full_text)
                zh_words = []
                for segment in chinese_chars:
                    if len(segment) >= 2:
                        for length in [2, 3, 4]:
                            for i in range(len(segment) - length + 1):
                                zh_words.append(segment[i:i+length])

                zh_stopwords = {'可以', '我們', '這個', '一門', '一個', '目前', '進行', '以及', '這些', '本報', '公司', '發展', '部分', '提供', '主要', '分析', '進行', '需要'}
                zh_words = [w for w in zh_words if w not in zh_stopwords]

                # Count frequencies
                top_eng = Counter(eng_words).most_common(10)
                top_zh = Counter(zh_words).most_common(10)

                col_kw1, col_kw2 = st.columns(2)
                with col_kw1:
                    st.write("**📌 英文核心關鍵字 TOP 10**")
                    if top_eng:
                        df_eng = pd.DataFrame(top_eng, columns=["關鍵字 (Keyword)", "出現頻次 (Frequency)"])
                        st.dataframe(df_eng, use_container_width=True)
                    else:
                        st.write("未偵測到足夠長度的英文單字。")

                with col_kw2:
                    st.write("**📌 中文高頻詞與片語 TOP 10**")
                    if top_zh:
                        df_zh = pd.DataFrame(top_zh, columns=["詞語 (Phrase)", "出現頻次 (Frequency)"])
                        st.dataframe(df_zh, use_container_width=True)
                    else:
                        st.write("未偵測到足夠長度的中文詞語。")

                # Section & Page Summary
                st.markdown('<div class="section-header">📋 各頁核心內容摘要</div>', unsafe_allow_html=True)
                
                for p_idx, p_content in pages_text:
                    clean_content = p_content.strip()
                    lines = [line.strip() for line in clean_content.split('\n') if line.strip()]
                    preview = " - ".join(lines[:3]) if lines else "（本頁無純文字內容）"
                    if len(preview) > 120:
                        preview = preview[:120] + "..."

                    with st.expander(f"📄 第 {p_idx} 頁 | 預覽: {preview}"):
                        if clean_content:
                            st.info(f"**本頁摘要與核心段落：**\n\n" + "\n".join(lines[:5]) + ("\n\n*(下略...)*" if len(lines) > 5 else ""))
                            st.write("**本頁完整內容：**")
                            st.text_area(label="頁面文字內容", value=clean_content, height=200, key=f"text_page_{p_idx}", label_visibility="collapsed")
                        else:
                            st.write("無文字可顯示（可能是掃描圖檔或空白頁面）。")

            except Exception as e:
                st.error(f"解析 PDF 檔案時發生錯誤: {str(e)}")
