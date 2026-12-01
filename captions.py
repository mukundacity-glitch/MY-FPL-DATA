"""Deterministic, evidence-aware X copy. ASCII ensures X weighted length == len."""
from pathlib import Path
import re
TAGS='#FPL #FantasyPremierLeague #FPLVortex'
MESSAGES={
 'Start Here':'Build your gameweek plan from the available Vortex dashboards. Check the coverage labels before using each report, and compare current forecasts, fixtures and transfer activity before you commit.',
 'Player Data':'Compare player prices, ownership and available performance metrics before making transfers. Look for repeatable returns and secure minutes rather than chasing last gameweek points alone.',
 'Insights':'Use the metric leaders as a shortlist, not automatic transfer instructions. Compare expected returns with price, minutes and availability before deciding which player fits your own squad.',
 'Transfer Picks':'Use these positional shortlists to compare transfer targets. Prioritize reliable minutes, fixture quality and expected returns, and weigh the gain against the cost of a points hit.',
 'Top 100 Template':'See which players the current top 100 managers own and captain. Use their published squads to assess template exposure and differentials, not as instructions to copy every popular pick.',
 'Top 100 Transfers':'Track the publicly revealed buys and sells of the current top 100 managers. Compare their moves with your own squad needs and the next fixtures rather than blindly chasing a trend.',
 'Team Form - Last 5':'Compare clubs over their last five completed league matches. Goals scored and conceded help identify attacking and defensive opportunities, but upcoming opponents still matter.',
 'Fixture Difficulty':'Compare the five lowest official fixture difficulty ratings for the next gameweek. Pair attractive matchups with secure minutes, player form and expected points before making moves.',
 'Price Watch':'Track confirmed price moves and observed net transfers before making a move. Transfer activity is not a guaranteed price prediction; compare expected points and wait for team news.',
 'Player xPts':'Compare the labeled expected points estimates when choosing starters, captains or transfer targets. Prioritize the upside that fits your squad, while accounting for minutes and uncertainty.',
 'Expected Minutes':'Use projected minutes to manage rotation and cameo risk. A player with reliable playing time may be a stronger transfer than a tempting differential who rarely gets a full match.',
 'Haul Potential':'Compare model estimates of double-digit returns when assessing captaincy and differential upside. A high haul estimate is not a promise; consider minutes and the expected return too.',
 'xPts Value':'Compare expected points per million to find budget efficiency. Balance strong value picks with premium captaincy options and avoid sacrificing secure minutes for price alone.'}
# Different useful endings allow exact length without filler or misleading claims.
ENDINGS=['Aim for a green arrow.','Plan for a green arrow.','Play for a green arrow.','Chase a green arrow.','Target a green arrow.','Think ahead for a green arrow.','Build toward a green arrow.','Make a plan for a green arrow.','Keep the green arrow in sight.','Green arrows take good decisions.','Give yourself a shot at a green arrow.','Make each decision count.','Make every transfer count.','Make your next move count.','Check the deadline first.','Check the latest team news.','Keep your squad flexible.','Avoid unnecessary hits.','Protect your free transfers.','Think about the next deadline.','Keep a long-term plan in mind.','Look for sustainable returns.','Back your own squad strategy.','Stay flexible until the deadline.','Compare your options carefully.','Use the numbers to guide your next move.','A green arrow is the goal, not a guarantee.','No single pick guarantees a green arrow.','Aim for better decisions and a green arrow.']
BRIDGES=['','Check injuries.','Watch minutes.','Check fixtures.','Review injuries.','Review team news.','Avoid late surprises.','Mind your team budget.','Watch for injury news.','Check press conferences.','Keep a free transfer in mind.','Plan beyond the next gameweek.','Review the latest availability.','Do not force an unnecessary hit.','Compare the alternatives in your squad.','Consider both upside and rotation risk.','Always review the latest team news first.']

def make_post(name,gw,p):
    # Every clause is original editorial guidance; report-specific data remains in its graphic.
    leads=[f'GW{int(gw)} | FPL Vortex | {name}.',f'GW{int(gw)} | {name}.',f'GW{int(gw)}: {name}.']
    for lead in leads:
      for end in ENDINGS:
        for bridge in BRIDGES:
            body=' '.join(x for x in (lead,MESSAGES[name],bridge,end) if x)
            post=body+'\n'+TAGS
            if 277<=len(post)<=280 and post.isascii() and len(re.findall(r'#[A-Za-z0-9_]+',post))==3:
                return body,TAGS,post
    raise ValueError(f'No compliant caption for {name} GW{gw}')

def write_caption(folder,key,name,gw,p,reason=None):
    if reason:
        body='DO NOT POST - '+reason; tags=''; post=body
    else: body,tags,post=make_post(name,gw,p)
    for suffix,content in [('caption',body),('hashtags',tags),('post',post)]:
        (Path(folder)/f'{key}_{suffix}.txt').write_text(content,encoding='utf-8')
