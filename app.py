import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import numpy as np

# 페이지 설정
st.set_page_config(page_title="AI 동적 수익 맵 (Million Unit)", layout="wide")

def run_simulation(inputs, rf_period):
    # --- 1. 변수 매핑 ---
    fixed_burn_rate = inputs['fixed_burn_rate']
    var_cost_unit = inputs['var_cost_unit']
    cash_reserve = inputs['cash_reserve']
    target_price = inputs['target_price']
    
    # [제약 해제된 시간 변수들]
    tm_plan = inputs['tm_plan']
    decision_latency = inputs['decision_latency']
    gate_count = inputs['gate_count']
    
    target_volume = inputs['target_volume'] 
    p = inputs['p']
    q = inputs['q']
    
    conversion_rate = inputs['conversion_rate']
    
    # --- 2. TM (Time to Market) 예측 [SRL 3대 요소 반영] ---
    mrl = inputs['mrl']
    trl = inputs['trl']
    irl = inputs['irl']
    
    target_level = 9
    
    mrl_gap = max(0, target_level - mrl)
    trl_gap = max(0, target_level - trl)
    irl_gap = max(0, target_level - irl)
    
    # 지연 계수: TRL, MRL, IRL 부족분만큼 출시 지연
    delay_factor = 1 + (trl_gap * 0.10) + (mrl_gap * 0.15) + (irl_gap * 0.15)
    
    decision_lag_months = (decision_latency * gate_count) / 30.0
    
    tm_pred = (tm_plan * delay_factor) + decision_lag_months
    launch_month = int(np.ceil(tm_pred)) + 1 

    # --- 3. 시뮬레이션 설정 ---
    months = 60 # 60개월(5년)
    
    # 램프업 효율 (기본 100% 가정)
    final_ramp_efficiency = 1.0 
    target_monthly_capa = (target_volume / 12.0) * final_ramp_efficiency

    results = []
    
    # 누적 변수 초기화
    cum_fixed_cost = 0  
    cum_sales = 0   
    cum_profit = 0  
    
    min_cash_balance = cash_reserve
    current_cash = cash_reserve
    cum_adopters = 0
    
    current_burn_rate = fixed_burn_rate
    ramp_up_duration = 12 

    # 0개월차 데이터
    results.append({
        "Month": 0,
        "Phase": "준비",
        "Cum Investment": 0,
        "Cum Sales": 0,
        "Cum Profit": 0,
        "Cash Balance": cash_reserve
    })

    for t in range(1, months + 1):
        phase = "개발(Dev)" if t < launch_month else "판매(Sales)"
        
        # 1. 비용 증가 (월 0.5%)
        cost_growth = 0.005 
        current_burn_rate = current_burn_rate * (1 + cost_growth)

        # 2. 수요 (Bass Model)
        potential_demand = 0
        if phase == "판매(Sales)":
            remaining_market = target_volume - cum_adopters
            adoption_rate_annual = p * remaining_market + q * (cum_adopters / target_volume) * remaining_market
            potential_demand = adoption_rate_annual / 12.0
            cum_adopters += potential_demand

        # 3. 공급 (S-Curve)
        current_capa = 0
        if phase == "판매(Sales)":
            months_since_launch = t - launch_month + 1
            x = (months_since_launch - (ramp_up_duration / 2)) 
            sigmoid = 1 / (1 + np.exp(-0.5 * x))
            current_capa = target_monthly_capa * sigmoid

        # 4. 매출/비용 계산
        sales_vol = 0
        revenue = 0
        var_cost = 0
        
        if phase == "판매(Sales)":
            real_demand = potential_demand * conversion_rate
            sales_vol = min(real_demand, current_capa)
            revenue = sales_vol * target_price
            var_cost = sales_vol * var_cost_unit
            
        # --- Invest 누적 ---
        cum_fixed_cost += current_burn_rate
        
        if t <= 6:
            cum_seed_active = cash_reserve * (t / 6.0)
        else:
            cum_seed_active = cash_reserve
            
        cum_invest = cum_seed_active + cum_fixed_cost
        
        # 5. Profit & Sales 누적
        cum_sales += revenue
        contribution_margin = revenue - var_cost
        cum_profit += contribution_margin
        
        # 6. Cash Balance Update
        total_expense = cum_fixed_cost
        current_cash = cash_reserve + cum_profit - total_expense
        
        if current_cash < min_cash_balance:
            min_cash_balance = current_cash
            
        results.append({
            "Month": t,
            "Phase": phase,
            "Cum Investment": cum_invest,
            "Cum Sales": cum_sales,
            "Cum Profit": cum_profit,
            "Cash Balance": current_cash
        })
        
    df = pd.DataFrame(results)
    
    # KPI 계산
    try:
        analysis_df = df[df['Month'] > 0]
        bet_df = analysis_df[analysis_df['Cum Profit'] >= analysis_df['Cum Investment']]
        bet = bet_df.iloc[0]['Month']
    except:
        bet = None

    if bet:
        bear = bet - tm_pred
    else:
        bear = None

    eval_month = min(rf_period, months)
    row = df.iloc[eval_month - 1]
    
    net_profit = row['Cash Balance'] - cash_reserve 
    risk_capital = cash_reserve - min_cash_balance 
    if risk_capital <= 0: risk_capital = 1
    
    rf = net_profit / risk_capital

    return df, tm_pred, bet, bear, rf

# --- UI 설정 ---
st.sidebar.title("🎛️ 수익맵 Input data 설정")

# 그래프 뷰 모드
st.sidebar.markdown("### 📈 그래프 뷰 모드")
use_log_scale = st.sidebar.checkbox("로그 스케일 (Log10) 적용", value=True, help="체크하면 Y축을 로그 스케일로 변환하여 보여줍니다.")

rf_period = st.sidebar.slider("RF 평가 기간 (개월)", 12, 60, 40)

st.sidebar.header("1. 재무 (Financial)")
cash_reserve = st.sidebar.number_input("초기 R&D 투자금 [원]", value=100000000.0, step=10000000.0, format="%.0f")
fixed_burn_rate = st.sidebar.number_input("월 고정비 (운영비) [원/월]", value=5000000.0, min_value=0.0, step=1000000.0, format="%.0f")
target_price = st.sidebar.number_input("제품 가격 [원]", value=50000.0, step=1000.0, format="%.0f")
var_cost_unit = st.sidebar.number_input("변동비 [원/개]", value=10000.0, step=1000.0, format="%.0f")

st.sidebar.header("2. 기술/시간 (Time & Tech)")
# [제약 해제]
tm_plan = st.sidebar.number_input("개발 계획 [개월]", value=6.0, min_value=0.1, step=1.0)
decision_latency = st.sidebar.number_input("의사결정 지연 [일/건]", value=3.0, min_value=0.0, step=0.5)
gate_count = st.sidebar.number_input("의사결정 횟수 [회]", value=10, min_value=0, step=1)

st.sidebar.markdown("#### 🏭 역량 준비도 (SRL)")
st.sidebar.caption("TRL/MRL/IRL이 낮으면 출시(TM)가 지연됩니다.")
trl = st.sidebar.slider("기술 준비도 (TRL)", 1, 9, 7)
mrl = st.sidebar.slider("제조 준비도 (MRL)", 1, 9, 4)
irl = st.sidebar.slider("통합 준비도 (IRL)", 1, 9, 5)

st.sidebar.header("3. 시장 (Market)")
target_volume = st.sidebar.number_input("연간 목표 판매량 [개/년]", value=500000.0)
p = st.sidebar.slider("혁신 계수 (p)", 0.0, 0.1, 0.03, format="%.3f")
q = st.sidebar.slider("모방 계수 (q)", 0.0, 1.0, 0.38)
conversion_rate = st.sidebar.slider("구매 전환율", 0.0, 1.0, 0.3)

inputs = {
    'fixed_burn_rate': fixed_burn_rate, 'var_cost_unit': var_cost_unit,
    'cash_reserve': cash_reserve, 'target_price': target_price,
    'tm_plan': tm_plan, 'decision_latency': decision_latency, 'gate_count': gate_count,
    'target_volume': target_volume, 'p': p, 'q': q,
    'trl': trl, 'mrl': mrl, 'irl': irl, 'conversion_rate': conversion_rate
}

# 계산 실행
df, tm, bet, bear, rf = run_simulation(inputs, rf_period)

# --- 메인 대시보드 ---
st.title("📊 제작 : 김명환_수익 맵 대시보드")
st.markdown("Reference(저서) : '바보야, 문제는 사업화야!'")
st.markdown("4대 핵심 지표에 대한 **전략적 인사이트**와 함께 시뮬레이션 결과를 확인하세요.")

st.divider()

# --- 4대 지표 & 전략 카드 ---
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric("TM (출시 시점)", f"{tm:.1f}개월", help="R&D 시작부터 제품/서비스의 시장 출시까지 걸리는 시간")
    st.info("**🚀 TM (시장 진입)**\n\n**Speed is Money**\nSRL(준비도) 확보가 늦어지면 시장 기회를 잃고 비용이 급증합니다.")

with col2:
    if bet:
        st.metric("BET (흑자 전환)", f"{bet}개월", help="누적 수익이 누적 투자비를 넘어서는 시점")
        st.success(f"**💰 BET (손익분기)**\n\n**생존의 첫 관문**\n이 시점까지 버틸 자금(Runway) 확보가 필수적입니다.")
    else:
        st.metric("BET", "미달성", delta="실패 위험", delta_color="inverse")
        st.error("**💰 BET (손익분기)**\n\n**자금 고갈 위험**\n60개월 내에 투자금을 회수하지 못합니다.")

with col3:
    if bear:
        st.metric("BEAR (회수 기간)", f"{bear:.1f}개월", help="출시(TM) 이후 투자금을 모두 회수하는 데 걸린 시간")
        st.info(f"**🏭 BEAR (회수속도)**\n\n**램프업 성적표**\n짧을수록 양산 안정화와 초기 시장 진입에 성공했음을 의미합니다.")
    else:
        st.metric("BEAR", "-", help="손익분기를 달성하지 못해 산출 불가")
        st.warning("**🏭 BEAR (회수속도)**\n\n**회수 불가**\n수익성이 낮거나 출시가 너무 늦습니다.")

with col4:
    st.metric(f"RF ({rf_period}개월)", f"{rf:.2f}배", delta="Good" if rf >= 3.0 else "Low", help=f"총 투자비 대비 {rf_period}개월 차 누적 수익 비율")
    st.info(f"**📈 RF (수익배수)**\n\n**사업 가치 증명**\n투자 대비 성과입니다. 통상 3.0배 이상을 목표로 합니다.")

st.divider()

# --- 차트 그리기 ---
fig = go.Figure()

# [핵심] 시각화용 데이터 변환 (백만 원 단위)
plot_df = df.copy()
for col in ['Cum Investment', 'Cum Sales', 'Cum Profit']:
    plot_df[col] = plot_df[col] / 1000000.0 

# 1. Invest (빨간 점선)
fig.add_trace(go.Scatter(
    x=plot_df['Month'], y=plot_df['Cum Investment'],
    customdata=df['Cum Investment'], # 호버에는 실제 원단위 표시
    mode='lines', name='Invest (누적 투자)',
    line=dict(color='red', width=3, dash='dash', shape='spline', smoothing=1.3),
    hovertemplate='%{customdata:,.0f}원<br>(%{y:,.1f}백만원)'
))

# 2. Sales (파란 실선)
fig.add_trace(go.Scatter(
    x=plot_df['Month'], y=plot_df['Cum Sales'],
    customdata=df['Cum Sales'], 
    mode='lines', name='Sales (누적 매출)',
    line=dict(color='blue', width=2, shape='spline', smoothing=1.3),
    hovertemplate='%{customdata:,.0f}원<br>(%{y:,.1f}백만원)'
))

# 3. Profit (초록 실선)
fig.add_trace(go.Scatter(
    x=plot_df['Month'], y=plot_df['Cum Profit'],
    customdata=df['Cum Profit'],
    mode='lines', name='Profit (누적 공헌이익)',
    line=dict(color='green', width=4, shape='spline', smoothing=1.3),
    fill='tonexty', 
    fillcolor='rgba(0, 255, 0, 0.1)',
    hovertemplate='%{customdata:,.0f}원<br>(%{y:,.1f}백만원)'
))

# 주요 포인트
fig.add_vline(x=tm, line_dash="solid", line_color="gray", annotation_text="TM")
if bet:
    try:
        # BET 위치도 백만 원 단위로 변환
        cross_val = plot_df.loc[df['Month'] == bet, 'Cum Investment'].values[0]
        fig.add_trace(go.Scatter(
            x=[bet], y=[cross_val],
            mode='markers+text', marker=dict(color='black', size=12, symbol='star'),
            name='Break-Even Point', text=["BET"], textposition="top center"
        ))
    except:
        pass

# Y축 로그 스케일 설정
yaxis_config = dict(
    title="금액 (단위: 백만원)",
    tickformat=",", 
)

if use_log_scale:
    yaxis_config.update(dict(
        type="log",
        dtick=1, 
        exponentformat="power" 
    ))

# [수정됨] X축 5개월 단위로 설정 (dtick=5)
fig.update_layout(
    height=600,
    title=f"Return Map Analysis ({'Log Scale' if use_log_scale else 'Linear Scale'})",
    yaxis=yaxis_config,
    hovermode="x unified",
    legend=dict(orientation="h", y=1.02, x=0.5, xanchor="center"),
    xaxis=dict(
        title="시간 (개월)",
        dtick=5,       # [핵심] X축 간격을 5개월로 설정
        range=[0, 60],
        gridcolor='lightgray'
    )
)

st.plotly_chart(fig, use_container_width=True)

with st.expander("데이터 상세 보기 (단위: 원)"):
    st.dataframe(df.style.format("{:,.0f}", subset=['Cum Investment', 'Cum Sales', 'Cum Profit']))