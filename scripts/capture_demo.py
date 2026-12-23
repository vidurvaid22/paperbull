"""Capture the real UI with fully synthetic API fixtures.

Run the Vite dev server, install playwright and Pillow, then run this script.
Only the demo browser receives the fixtures; no backend or database is changed.
"""
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
from math import sin
from playwright.sync_api import sync_playwright, expect
import os
from io import BytesIO
from PIL import Image

out=Path(os.environ.get("PAPERBULL_SCREEN_DIR", Path(__file__).resolve().parents[1] / "docs" / "images"))
out.mkdir(parents=True,exist_ok=True)
today=date(2026,12,22)
stamp="2026-12-22T20:00:00Z"
def series(start, end, count=251):
    return [{"date":(today-timedelta(days=count-1-i)).isoformat(),
             "close": round(start+(end-start)*i/(count-1)+2*sin(i*.19)*sin(i*3.14159/(count-1)),2)}
            for i in range(count)]
rows=series(162,220)
benchmarks=[("SPY",605.45,.54),("RSP",184.72,-.50),("QQQ",525.88,1.21),("IWM",221.13,-.80),("VIX",19.22,2.30)]
pulse={"retrieved_at":stamp,"note":"Synthetic demonstration fixture","items":[
    {"symbol":s,"name":s,"description":s,"unit":"points" if s=="VIX" else "USD","status":"available","last_close":v,"previous_close":v/(1+c/100),"as_of":today.isoformat(),"change_pct":c,"sparkline":series(v*.98,v,25),"stale":False}
    for s,v,c in benchmarks]}
def pos(s,q,basis,mark):
    return dict(symbol=s,quantity=q,basis_cents=q*basis,mark_cents=mark,as_of=stamp,marked_at=stamp,market_value_cents=q*mark,unrealized_cents=q*(mark-basis),stale=False)
positions=[pos("AAPL",20,20000,22000),pos("MSFT",30,36500,41000),pos("NVDA",80,11700,12500)]
cash=10000000-sum(p["basis_cents"] for p in positions)
equity=cash+sum(p["market_value_cents"] for p in positions)
history=[dict(id=i+1,recorded_at=(datetime(2026,12,22,20,tzinfo=timezone.utc)-timedelta(days=29-i)).isoformat(),
              equity_cents=round(10000000+(equity-10000000)*i/29+35000*sin(.6*i)*sin(3.14159*i/29)),reason="mark") for i in range(30)]
orders=[dict(id=i+1,quote_id=f"demo-{i}",symbol=p["symbol"],side="buy",quantity=p["quantity"],price_cents=p["basis_cents"]//p["quantity"],notional_cents=p["basis_cents"],realized_cents=0,as_of=stamp,filled_at="2026-11-23T14:30:00Z") for i,p in enumerate(positions)]
account=dict(starting_cash_cents=10000000,cash_cents=cash,equity_cents=equity,total_pnl_cents=equity-10000000,realized_cents=0,unrealized_cents=equity-10000000,positions=positions,orders=orders,history=history,source="demo",simulation=True,day_pnl_cents=equity-history[-2]["equity_cents"],last_snapshot_at=stamp)
def evidence(id,category,title,data):
    return dict(id=id,category=category,title=title,url="https://example.com",data=data,retrieved_on=today.isoformat())
evid=[evidence("FUND","fundamentals","Synthetic financial inputs",{"currency":"USD","metrics":{"totalRevenue":100000000000,"revenueGrowth":.08,"profitMargins":.21,"trailingPE":28}}),evidence("ANALYST","analysts","Synthetic analyst distribution",{"targets":{"low":180,"high":265,"mean":240}}),evidence("MARKET","sentiment","Synthetic benchmark",{}),evidence("NEWS1","sentiment","Example company reports revenue growth",{"publisher":"Demo source","summary":"Fictional source for interface demonstration."}),evidence("NEWS2","sentiment","Example company faces higher costs",{"publisher":"Demo source","summary":"Fictional source for interface demonstration."})]
def comp(score,rationale,ids):
    return dict(score=score,rationale=rationale,evidence_ids=ids)
assessment=dict(technical=comp(8,"Price is above its long-term moving average [TECH].",["TECH"]),fundamentals=comp(6.5,"Positive margins and revenue growth; valuation remains elevated [FUND].",["FUND"]),analysts=comp(7,"Reported targets suggest moderate upside [ANALYST].",["ANALYST"]),sentiment=comp(5,"Mixed news tone; positive benchmark trend [NEWS1] [NEWS2] [MARKET].",["NEWS1","NEWS2","MARKET"]),risk="moderate",risk_summary="Valuation and volatility warrant caution [FUND] [TECH].",bull_case="Positive growth and trend [FUND] [TECH].",bear_case="Higher valuation and mixed news tone [FUND] [NEWS2].",catalysts=[],uncertainties=["Synthetic data for display only."])
technical=dict(symbol="AAPL",as_of=today.isoformat(),observations=len(rows),last_close=rows[-1]["close"],period_return_pct=(220/162-1)*100,sma_20=216,sma_50=214,sma_200=198,rsi_14=58.5,macd=1.2,macd_signal_9=.8,macd_histogram=.4,annualized_volatility_pct=22.3,note="Synthetic sample.")
research=dict(symbol="AAPL",model="qwen3:4b",research_date=today.isoformat(),horizon="6–12 months",technical=technical,evidence=evid,assessment=assessment,score=6.75,rating="NO_BUY",rating_reasons=["Score below the experimental threshold."],weights={"technical":.3,"fundamentals":.3,"analysts":.2,"sentiment":.2},buy_threshold=7.5,disclaimer="Synthetic demonstration, not investment advice.",quantitative_facts={"analysts":{"positive_share_pct":70,"total":30,"counts":{"strongBuy":6,"buy":15,"hold":7,"sell":1,"strongSell":1},"current":220,"mean_target":240,"mean_target_upside_pct":9.09},"sentiment":{"news_labels":[{"id":"NEWS1","sentiment":"positive"},{"id":"NEWS2","sentiment":"negative"}]}})
def handle(route):
    url=route.request.url
    if url.endswith("/health"): value={"status":"ok"}
    elif url.endswith("/market/pulse"): value=pulse
    elif url.endswith("/paper/portfolio"): value=account
    elif "/history?" in url: value=dict(symbol=url.split("/history?")[0].rsplit("/",1)[1],period="1y",observations=len(rows),prices=rows)
    elif url.endswith("/research"): value=research
    else:
        route.fulfill(status=404,json={"detail":"Not included in demo fixture"});return
    route.fulfill(json=value)
with sync_playwright() as p:
    executable = os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
    launch_options = {"executable_path": executable} if executable else {}
    browser=p.chromium.launch(headless=True, **launch_options, args=["--no-sandbox","--disable-dev-shm-usage","--single-process","--no-zygote","--disable-gpu"])
    page=browser.new_page(viewport={"width":1440,"height":1050},device_scale_factor=1)
    errors=[]
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/health",handle); page.route("**/api/**",handle)
    frames = []
    def frame():
        frames.append(Image.open(BytesIO(page.screenshot(animations="disabled"))).convert("RGB"))
    page.goto(os.getenv("PAPERBULL_BASE_URL", "http://127.0.0.1:5173"))
    expect(page.get_by_role("heading",name="Portfolio",exact=True)).to_be_visible()
    expect(page.get_by_text("$102,390.00",exact=True).first).to_be_visible()
    expect(page.get_by_role("button",name="View SPY benchmark chart")).to_contain_text("605.45")
    frame()
    page.screenshot(path=str(out/"dashboard.png"),animations="disabled",full_page=True)
    page.get_by_role("button",name="View AAPL chart").click()
    expect(page.get_by_role("button",name="Research AAPL",exact=True)).to_be_visible()
    frame()
    page.get_by_role("button",name="Research AAPL",exact=True).click()
    expect(page.get_by_text("6.75",exact=True)).to_be_visible()
    frame()
    page.screenshot(path=str(out/"research.png"),animations="disabled",full_page=True)
    page.get_by_role("button",name="Paper trading",exact=True).click()
    expect(page.get_by_role("heading",name="Account performance")).to_be_visible()
    expect(page.get_by_text("$102,390.00",exact=True).first).to_be_visible()
    frame()
    page.screenshot(path=str(out/"paper-trading.png"),animations="disabled",full_page=True)
    frames[0].save(out/"walkthrough.gif", save_all=True, append_images=frames[1:], duration=[2500, 2000, 3500, 3500], loop=0, optimize=True)
    assert not errors,errors
    print("Verified dashboard, research, and paper trading screens using deterministic mock data.")
    browser.close()
