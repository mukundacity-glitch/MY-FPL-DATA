"""Offline reproducible preview from the dated public API sample; no fake media."""
import argparse,json
from pathlib import Path
from price_watch import render,price_rows,HEADERS
from dashboard import fetch_media
ROOT=Path(__file__).parent

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--with-media',action='store_true');parser.add_argument('--draft',action='store_true',help='Explicit incomplete preview; not for posting');parser.add_argument('--output',default=str(ROOT/'output/Graphics/price_watch.png'));args=parser.parse_args()
    snap=json.loads((ROOT/'data/price_watch/api_preview.json').read_text());players=[]
    for id,name,club,pos,price,gw,season,ins,outs,code,team_code in snap['players']:
        players.append(dict(id=id,name=name,club=club,pos=pos,price=price/10,gw_change=gw/10,season_change=season/10,net_transfers=ins-outs,player_code=code,team_code=team_code))
    media=fetch_media(players,{(p['name'],p['club']) for p in players}) if args.with_media or not args.draft else {}
    report={'title':'PRICE WATCH','subtitle':f'Official FPL API · upcoming GW{snap["next_gameweek"]} · retrieved 01 Dec 2026','rows':price_rows(players),'headers':HEADERS,'kind':'price_watch','metric':5}
    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True);render(path,report,media,allow_incomplete_preview=args.draft)
    path.with_name('price_watch_caption.txt').write_text(('PREVIEW ONLY — DO NOT POST\n' if args.draft else '')+'FPL Vortex | Price Watch | 1 Dec 2026\n8 confirmed price risers and 8 confirmed fallers from official FPL data. Net transfer bars are relative activity, not forecast probability.\n',encoding='utf-8')
    path.with_name('price_watch_hashtags.txt').write_text('#FPL #FantasyPremierLeague #FPLCommunity #FPLVortex #PriceWatch\n')
if __name__=='__main__':main()
