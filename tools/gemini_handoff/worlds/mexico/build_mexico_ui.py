#!/usr/bin/env python3
"""Author, check, archive, and update the PES-grade dual-orientation Runtime UI (ui-worldcup-hud) for Mexico World Cup 2026."""
from __future__ import annotations

import json
import uuid

import mexico_cli as mc

UI_ID = "ui-worldcup-hud"

SVGS = {
    "hudHeaderSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="820" height="148" viewBox="0 0 820 148"><path fill="#082e30" d="M4 4h812v119l-22 21H4z"/><path fill="#178674" d="M4 4h812v7H4z"/><path fill="#f2d3a6" d="M275 4h270v7H275z"/><path fill="#d95e48" d="M545 4h271v7H545z"/><path stroke="#4d8179" fill="none" d="M175 119h470m-440 7h409"/></svg>""",
    "fiestaBarSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="820" height="116" viewBox="0 0 820 116"><path fill="#143d40" d="M4 3h812v94l-16 15H4z"/><path fill="#e4a763" d="M4 3h6v109H4z"/><path stroke="#396966" d="M23 49h703"/></svg>""",
    "dialogPanelSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="960" height="400" viewBox="0 0 960 400"><path fill="#092d31" d="M4 3h952v366l-27 27H4z"/><path fill="#257b68" d="M4 3h952v9H4z"/><path fill="#ead4ab" d="M324 3h310v9H324z"/><path fill="#c95343" d="M634 3h322v9H634z"/><path stroke="#427a70" d="M32 65h896"/></svg>""",
    "btnEmeraldSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="896" height="46" viewBox="0 0 896 46"><path fill="#16564f" d="M2 2h892v32l-10 10H2z"/><path fill="#edbb73" d="M2 2h6v42H2z"/></svg>""",
    "btnGoldSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="140" height="54" viewBox="0 0 140 54"><path fill="#124846" d="M1 2h138v40l-10 10H1z"/><path fill="#48ab92" d="M1 2h138v3H1z"/><path fill="#e6b164" d="M121 50l16-16v7l-9 9z"/></svg>""",
    "btnRedSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="120" height="44" viewBox="0 0 120 44">
  <defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#941d2b" stop-opacity="0.95"/><stop offset="100%" stop-color="#69111c" stop-opacity="0.95"/></linearGradient></defs>
  <rect x="4" y="4" width="112" height="36" rx="10" fill="url(#bg)" stroke="#f7d47c" stroke-width="2"/>
</svg>""",
    "radarSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="280" height="196" viewBox="0 0 280 196">
  <defs><linearGradient id="rbg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0a3323" stop-opacity="0.86"/><stop offset="100%" stop-color="#062116" stop-opacity="0.86"/></linearGradient></defs>
  <rect x="4" y="4" width="272" height="188" rx="12" fill="url(#rbg)" stroke="#d9a436" stroke-width="2"/>
  <rect x="16" y="34" width="248" height="148" fill="none" stroke="#7fe8c9" stroke-width="1.5"/>
  <rect x="139" y="34" width="2" height="148" fill="#7fe8c9"/>
  <circle cx="140" cy="108" r="22" fill="none" stroke="#7fe8c9" stroke-width="1.5"/>
  <rect x="16" y="68" width="36" height="80" fill="none" stroke="#7fe8c9" stroke-width="1.2"/>
  <rect x="228" y="68" width="36" height="80" fill="none" stroke="#7fe8c9" stroke-width="1.2"/>
</svg>""",
    "powerBgSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="360" height="34" viewBox="0 0 360 34">
  <defs><linearGradient id="pbg" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#091f1a" stop-opacity="0.92"/><stop offset="100%" stop-color="#05120f" stop-opacity="0.92"/></linearGradient></defs>
  <rect x="3" y="3" width="354" height="28" rx="9" fill="url(#pbg)" stroke="#f0c14b" stroke-width="2"/>
</svg>""",
    "powerFillSkin.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="240" height="16" viewBox="0 0 240 16">
  <defs><linearGradient id="pf" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#25e87e" stop-opacity="0.98"/><stop offset="65%" stop-color="#ffd23f" stop-opacity="0.98"/><stop offset="100%" stop-color="#ff3b4e" stop-opacity="0.98"/></linearGradient></defs>
  <rect x="0" y="0" width="240" height="16" rx="5" fill="url(#pf)"/>
</svg>""",
    "dotHome.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">
  <circle cx="6" cy="6" r="4.5" fill="#1ee881" stroke="#062819" stroke-width="1.5"/>
</svg>""",
    "dotAway.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">
  <circle cx="6" cy="6" r="4.5" fill="#ff4d63" stroke="#2c080e" stroke-width="1.5"/>
</svg>""",
    "dotActive.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <circle cx="8" cy="8" r="6" fill="#ffd83b" stroke="#ffffff" stroke-width="2"/>
</svg>""",
    "dotBall.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">
  <circle cx="6" cy="6" r="4.5" fill="#ffffff" stroke="#f5c542" stroke-width="1.5"/>
</svg>""",
}


def build_radar_dots_html() -> str:
    # Pitch center inside 280x196 radarPanel is (140, 108)
    lines = []
    for i in range(1, 12):
        lines.append(
            f'        <div data-u-type="image" data-u-name="dotHome{i}" src="../images/dotHome.svg" style="position:absolute;left:134px;top:102px;width:12px;height:12px;z-index:3;"></div>'
        )
    for i in range(1, 12):
        lines.append(
            f'        <div data-u-type="image" data-u-name="dotAway{i}" src="../images/dotAway.svg" style="position:absolute;left:134px;top:102px;width:12px;height:12px;z-index:3;"></div>'
        )
    lines.append(
        '        <div data-u-type="image" data-u-name="dotActive" src="../images/dotActive.svg" style="position:absolute;left:132px;top:100px;width:16px;height:16px;z-index:5;"></div>'
    )
    lines.append(
        '        <div data-u-type="image" data-u-name="dotBall" src="../images/dotBall.svg" style="position:absolute;left:134px;top:102px;width:12px;height:12px;z-index:6;"></div>'
    )
    return "\n".join(lines)


RADAR_DOTS = build_radar_dots_html()

LANDSCAPE_HTML = f"""<!doctype html>
<html lang="zh-CN">
  <head><meta charset="utf-8" /></head>
  <body>
    <div data-u-type="div" data-u-name="ui-worldcup-hud" style="position:absolute;left:0px;top:0px;width:1920px;height:1080px;background-color:rgba(0,0,0,0);z-index:20;">
      <div data-u-type="div" data-u-name="hudRoot" style="position:absolute;left:64px;top:82px;width:820px;height:148px;background-color:rgba(0,0,0,0);z-index:10;">
        <div data-u-type="image" data-u-name="hudHeaderSkin" src="../images/hudHeaderSkin.svg" style="position:absolute;left:0px;top:0px;width:820px;height:148px;z-index:0;"></div>
        <div data-u-type="text" data-u-name="title" style="position:absolute;left:20px;top:14px;width:780px;height:34px;font-size:21px;font-weight:700;color:#ffd994;text-align:center;line-height:30px;z-index:2;">COPA MUNDIAL 2026 · 实况11v11全队切人 · 控球: #10 仔仔(队长CF)</div>
        <div data-u-type="text" data-u-name="score" style="position:absolute;left:180px;top:50px;width:460px;height:50px;font-size:34px;font-weight:700;color:#ffffff;text-align:center;line-height:48px;z-index:2;">MEX 0 : 0 RIVAL   01:30</div>
        <div data-u-type="button" data-u-name="cameraBtn" style="position:absolute;left:16px;top:78px;width:150px;height:64px;background-color:#165753;z-index:5;">
          <div data-u-type="text" data-u-name="cameraLabel" style="position:absolute;left:0px;top:0px;width:150px;height:64px;font-size:22px;color:#fff0bd;text-align:center;line-height:64px;z-index:2;">镜头 · 转播</div>
        </div>
        <div data-u-type="button" data-u-name="travelBtn" style="position:absolute;left:180px;top:102px;width:110px;height:38px;background-color:#165753;z-index:5;">
          <div data-u-type="text" data-u-name="travelLabel" style="position:absolute;left:0px;top:0px;width:110px;height:38px;font-size:17px;color:#fff0bd;text-align:center;line-height:30px;z-index:2;">城铁</div>
        </div>
        <div data-u-type="text" data-u-name="mode" style="position:absolute;left:300px;top:102px;width:340px;height:38px;font-size:18px;color:#a8efe4;text-align:center;line-height:30px;z-index:2;">11 对 11 · 正式比赛</div>
        <div data-u-type="button" data-u-name="subtitleModeBtn" style="position:absolute;left:658px;top:79px;width:152px;height:64px;background-color:#165753;z-index:5;">
          <div data-u-type="text" data-u-name="subtitleModeLabel" style="position:absolute;left:0px;top:0px;width:152px;height:64px;font-size:22px;color:#fff0bd;text-align:center;line-height:64px;z-index:2;">字幕 · 自动</div>
        </div>
      </div>

      <div data-u-type="div" data-u-name="kingdomPanel" style="position:absolute;left:64px;top:236px;width:820px;height:116px;background-color:rgba(0,0,0,0);z-index:10;">
        <div data-u-type="image" data-u-name="fiestaBarSkin" src="../images/fiestaBarSkin.svg" style="position:absolute;left:0px;top:0px;width:820px;height:116px;z-index:0;"></div>
        <div data-u-type="image" data-u-name="coinIcon" src="../images/kingdomCoin.svg" style="position:absolute;left:18px;top:14px;width:32px;height:32px;z-index:2;"></div>
        <div data-u-type="text" data-u-name="stats" style="position:absolute;left:58px;top:14px;width:180px;height:34px;font-size:20px;color:#ffd994;line-height:32px;z-index:2;">金币 40</div>
        <div data-u-type="image" data-u-name="crownIcon" src="../images/kingdomCrown.svg" style="position:absolute;left:252px;top:14px;width:32px;height:32px;z-index:2;"></div>
        <div data-u-type="text" data-u-name="crownsText" style="position:absolute;left:292px;top:14px;width:210px;height:34px;font-size:20px;color:#ffd994;line-height:32px;z-index:2;">太阳金徽 0/14</div>
        <div data-u-type="image" data-u-name="speedIcon" src="../images/kingdomSpeed.svg" style="position:absolute;left:516px;top:14px;width:32px;height:32px;z-index:2;"></div>
        <div data-u-type="text" data-u-name="speedText" style="position:absolute;left:552px;top:14px;width:172px;height:34px;font-size:20px;color:#9de7ff;line-height:32px;z-index:2;">速度 6.5 · 体力 100</div>
        <div data-u-type="text" data-u-name="hint" style="position:absolute;left:20px;top:52px;width:710px;height:54px;font-size:18px;color:#d6f7f0;text-align:center;line-height:28px;z-index:2;">实况全队切人联动：传球自动切接应球员 · 仔仔队长智能前插抢点</div>
        <div data-u-type="button" data-u-name="dismissSubtitleBtn" style="position:absolute;left:738px;top:39px;width:72px;height:70px;background-color:#165753;z-index:5;">
          <div data-u-type="text" data-u-name="dismissSubtitleLabel" style="position:absolute;left:0px;top:0px;width:72px;height:70px;font-size:38px;color:#fff0bd;text-align:center;line-height:70px;z-index:2;">×</div>
        </div>
      </div>

      <div data-u-type="div" data-u-name="actionBarRoot" style="position:absolute;left:966px;top:116px;width:888px;height:60px;background-color:rgba(0,0,0,0);z-index:15;">
        <div data-u-type="button" data-u-name="btnSwitchPlayer" style="position:absolute;left:0px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnSwitchSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnSwitchLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#fff2d8;text-align:center;line-height:26px;z-index:2;">光标切人 L</div>
        </div>
        <div data-u-type="button" data-u-name="btnPassShort" style="position:absolute;left:148px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnPassSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnPassLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#9ef7dc;text-align:center;line-height:26px;z-index:2;">地面短传 Q</div>
        </div>
        <div data-u-type="button" data-u-name="btnThroughBall" style="position:absolute;left:296px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnThroughSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnThroughLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#ffffff;text-align:center;line-height:26px;z-index:2;">妙传直塞 Z</div>
        </div>
        <div data-u-type="button" data-u-name="btnHighCross" style="position:absolute;left:444px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnCrossSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnCrossLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#a8e6ff;text-align:center;line-height:26px;z-index:2;">高球传中 X</div>
        </div>
        <div data-u-type="button" data-u-name="btnInteract" style="position:absolute;left:592px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnInteractSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnInteractLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#ffd466;text-align:center;line-height:26px;z-index:2;">蓄力射门 E</div>
        </div>
        <div data-u-type="button" data-u-name="btnToggleWorld" style="position:absolute;left:740px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnToggleSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnToggleLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#ffb8d9;text-align:center;line-height:26px;z-index:2;">全景街区 B</div>
        </div>
      </div>

      <div data-u-type="div" data-u-name="powerBarRoot" style="position:absolute;left:1230px;top:184px;width:360px;height:34px;background-color:rgba(0,0,0,0);z-index:18;">
        <div data-u-type="image" data-u-name="powerBgSkin" src="../images/powerBgSkin.svg" style="position:absolute;left:0px;top:0px;width:360px;height:34px;z-index:0;"></div>
        <div data-u-type="text" data-u-name="powerLabel" style="position:absolute;left:12px;top:4px;width:96px;height:26px;font-size:15px;font-weight:700;color:#ffe699;line-height:24px;z-index:2;">射门蓄力</div>
        <div data-u-type="image" data-u-name="powerFill" src="../images/powerFillSkin.svg" style="position:absolute;left:106px;top:9px;width:240px;height:16px;z-index:2;"></div>
      </div>

      <div data-u-type="div" data-u-name="radarPanel" style="position:absolute;left:70px;top:373px;width:280px;height:196px;background-color:rgba(0,0,0,0);z-index:12;">
        <div data-u-type="image" data-u-name="radarSkin" src="../images/radarSkin.svg" style="position:absolute;left:0px;top:0px;width:280px;height:196px;z-index:0;"></div>
        <div data-u-type="text" data-u-name="radarLabel" style="position:absolute;left:12px;top:8px;width:256px;height:24px;font-size:14px;font-weight:700;color:#ffe484;text-align:center;line-height:20px;z-index:2;">实况2D战术雷达 · 4-3-3</div>
{RADAR_DOTS}
      </div>

      <div data-u-type="div" data-u-name="npcDialogPanel" style="position:absolute;left:480px;top:322px;width:960px;height:400px;background-color:rgba(0,0,0,0);z-index:30;">
        <div data-u-type="image" data-u-name="dialogBgSkin" src="../images/dialogPanelSkin.svg" style="position:absolute;left:0px;top:0px;width:960px;height:400px;z-index:0;"></div>
        <div data-u-type="text" data-u-name="npcNameText" style="position:absolute;left:32px;top:22px;width:620px;height:38px;font-size:24px;font-weight:700;color:#f8d264;line-height:34px;z-index:2;">卡洛斯主帅 · 墨西哥国家队战术教练</div>
        <div data-u-type="text" data-u-name="npcZoneBadge" style="position:absolute;left:664px;top:24px;width:140px;height:34px;font-size:17px;color:#7ef0d8;text-align:right;line-height:30px;z-index:2;">阿兹特克球场</div>
        <div data-u-type="button" data-u-name="closeDialogBtn" style="position:absolute;left:816px;top:18px;width:120px;height:44px;z-index:3;">
          <div data-u-type="image" data-u-name="closeDialogSkin" src="../images/btnRedSkin.svg" style="position:absolute;left:0px;top:0px;width:120px;height:44px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="closeDialogLabel" style="position:absolute;left:12px;top:8px;width:96px;height:28px;font-size:16px;font-weight:700;color:#ffffff;text-align:center;line-height:24px;z-index:2;">关闭 ESC</div>
        </div>
        <div data-u-type="text" data-u-name="npcBodyText" style="position:absolute;left:36px;top:82px;width:888px;height:132px;font-size:21px;color:#f3f7f5;line-height:31px;z-index:2;">欢迎来到2026美加墨世界杯揭幕战圣地阿兹特克球场！</div>
        <div data-u-type="button" data-u-name="opt1Btn" style="position:absolute;left:32px;top:232px;width:896px;height:46px;z-index:3;">
          <div data-u-type="image" data-u-name="opt1Skin" src="../images/btnEmeraldSkin.svg" style="position:absolute;left:0px;top:0px;width:896px;height:46px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="opt1Label" style="position:absolute;left:20px;top:8px;width:856px;height:30px;font-size:18px;font-weight:700;color:#ffe694;line-height:26px;z-index:2;">[1] 立即披挂上阵，开启实况11v11全队切人对抗！</div>
        </div>
        <div data-u-type="button" data-u-name="opt2Btn" style="position:absolute;left:32px;top:286px;width:896px;height:46px;z-index:3;">
          <div data-u-type="image" data-u-name="opt2Skin" src="../images/btnEmeraldSkin.svg" style="position:absolute;left:0px;top:0px;width:896px;height:46px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="opt2Label" style="position:absolute;left:20px;top:8px;width:856px;height:30px;font-size:18px;font-weight:700;color:#ffffff;line-height:26px;z-index:2;">[2] 进入点球大战特训模式</div>
        </div>
        <div data-u-type="button" data-u-name="opt3Btn" style="position:absolute;left:32px;top:340px;width:896px;height:46px;z-index:3;">
          <div data-u-type="image" data-u-name="opt3Skin" src="../images/btnEmeraldSkin.svg" style="position:absolute;left:0px;top:0px;width:896px;height:46px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="opt3Label" style="position:absolute;left:20px;top:8px;width:856px;height:30px;font-size:18px;font-weight:700;color:#b8f5e8;line-height:26px;z-index:2;">[3] 领取阿兹特克射手悬赏任务（进球奖励 +30 金币）</div>
        </div>
      </div>
    </div>
  </body>
</html>
"""

PORTRAIT_HTML = f"""<!doctype html>
<html lang="zh-CN">
  <head><meta charset="utf-8" /></head>
  <body>
    <div data-u-type="div" data-u-name="ui-worldcup-hud" style="position:absolute;left:0px;top:0px;width:1170px;height:2532px;background-color:rgba(0,0,0,0);z-index:20;">
      <div data-u-type="div" data-u-name="hudRoot" style="position:absolute;left:175px;top:150px;width:820px;height:148px;background-color:rgba(0,0,0,0);z-index:10;">
        <div data-u-type="image" data-u-name="hudHeaderSkin" src="../images/hudHeaderSkin.svg" style="position:absolute;left:0px;top:0px;width:820px;height:148px;z-index:0;"></div>
        <div data-u-type="text" data-u-name="title" style="position:absolute;left:20px;top:14px;width:780px;height:34px;font-size:21px;font-weight:700;color:#ffd994;text-align:center;line-height:30px;z-index:2;">COPA MUNDIAL 2026 · 实况11v11全队切人</div>
        <div data-u-type="text" data-u-name="score" style="position:absolute;left:180px;top:50px;width:460px;height:50px;font-size:34px;font-weight:700;color:#ffffff;text-align:center;line-height:48px;z-index:2;">MEX 0 : 0 RIVAL   01:30</div>
        <div data-u-type="button" data-u-name="cameraBtn" style="position:absolute;left:16px;top:78px;width:150px;height:64px;background-color:#165753;z-index:5;">
          <div data-u-type="text" data-u-name="cameraLabel" style="position:absolute;left:0px;top:0px;width:150px;height:64px;font-size:22px;color:#fff0bd;text-align:center;line-height:64px;z-index:2;">镜头 · 转播</div>
        </div>
        <div data-u-type="button" data-u-name="travelBtn" style="position:absolute;left:180px;top:102px;width:110px;height:38px;background-color:#165753;z-index:5;">
          <div data-u-type="text" data-u-name="travelLabel" style="position:absolute;left:0px;top:0px;width:110px;height:38px;font-size:17px;color:#fff0bd;text-align:center;line-height:30px;z-index:2;">城铁</div>
        </div>
        <div data-u-type="text" data-u-name="mode" style="position:absolute;left:300px;top:102px;width:340px;height:38px;font-size:18px;color:#a8efe4;text-align:center;line-height:30px;z-index:2;">11 对 11 · 正式比赛</div>
        <div data-u-type="button" data-u-name="subtitleModeBtn" style="position:absolute;left:658px;top:79px;width:152px;height:64px;background-color:#165753;z-index:5;">
          <div data-u-type="text" data-u-name="subtitleModeLabel" style="position:absolute;left:0px;top:0px;width:152px;height:64px;font-size:22px;color:#fff0bd;text-align:center;line-height:64px;z-index:2;">字幕 · 自动</div>
        </div>
      </div>

      <div data-u-type="div" data-u-name="kingdomPanel" style="position:absolute;left:175px;top:308px;width:820px;height:116px;background-color:rgba(0,0,0,0);z-index:10;">
        <div data-u-type="image" data-u-name="fiestaBarSkin" src="../images/fiestaBarSkin.svg" style="position:absolute;left:0px;top:0px;width:820px;height:116px;z-index:0;"></div>
        <div data-u-type="image" data-u-name="coinIcon" src="../images/kingdomCoin.svg" style="position:absolute;left:18px;top:14px;width:32px;height:32px;z-index:2;"></div>
        <div data-u-type="text" data-u-name="stats" style="position:absolute;left:58px;top:14px;width:180px;height:34px;font-size:20px;color:#ffd994;line-height:32px;z-index:2;">金币 40</div>
        <div data-u-type="image" data-u-name="crownIcon" src="../images/kingdomCrown.svg" style="position:absolute;left:252px;top:14px;width:32px;height:32px;z-index:2;"></div>
        <div data-u-type="text" data-u-name="crownsText" style="position:absolute;left:292px;top:14px;width:210px;height:34px;font-size:20px;color:#ffd994;line-height:32px;z-index:2;">太阳金徽 0/14</div>
        <div data-u-type="image" data-u-name="speedIcon" src="../images/kingdomSpeed.svg" style="position:absolute;left:516px;top:14px;width:32px;height:32px;z-index:2;"></div>
        <div data-u-type="text" data-u-name="speedText" style="position:absolute;left:552px;top:14px;width:172px;height:34px;font-size:20px;color:#9de7ff;line-height:32px;z-index:2;">速度 6.5 · 体力 100</div>
        <div data-u-type="text" data-u-name="hint" style="position:absolute;left:20px;top:52px;width:710px;height:54px;font-size:18px;color:#d6f7f0;text-align:center;line-height:28px;z-index:2;">传球自动切接应球员 · 仔仔队长智能前插抢点</div>
        <div data-u-type="button" data-u-name="dismissSubtitleBtn" style="position:absolute;left:738px;top:39px;width:72px;height:70px;background-color:#165753;z-index:5;">
          <div data-u-type="text" data-u-name="dismissSubtitleLabel" style="position:absolute;left:0px;top:0px;width:72px;height:70px;font-size:38px;color:#fff0bd;text-align:center;line-height:70px;z-index:2;">×</div>
        </div>
      </div>

      <div data-u-type="div" data-u-name="actionBarRoot" style="position:absolute;left:141px;top:436px;width:888px;height:60px;background-color:rgba(0,0,0,0);z-index:15;">
        <div data-u-type="button" data-u-name="btnSwitchPlayer" style="position:absolute;left:0px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnSwitchSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnSwitchLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#fff2d8;text-align:center;line-height:26px;z-index:2;">光标切人</div>
        </div>
        <div data-u-type="button" data-u-name="btnPassShort" style="position:absolute;left:148px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnPassSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnPassLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#9ef7dc;text-align:center;line-height:26px;z-index:2;">地面短传</div>
        </div>
        <div data-u-type="button" data-u-name="btnThroughBall" style="position:absolute;left:296px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnThroughSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnThroughLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#ffffff;text-align:center;line-height:26px;z-index:2;">妙传直塞</div>
        </div>
        <div data-u-type="button" data-u-name="btnHighCross" style="position:absolute;left:444px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnCrossSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnCrossLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#a8e6ff;text-align:center;line-height:26px;z-index:2;">高球传中</div>
        </div>
        <div data-u-type="button" data-u-name="btnInteract" style="position:absolute;left:592px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnInteractSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnInteractLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#ffd466;text-align:center;line-height:26px;z-index:2;">蓄力射门</div>
        </div>
        <div data-u-type="button" data-u-name="btnToggleWorld" style="position:absolute;left:740px;top:3px;width:140px;height:54px;z-index:2;">
          <div data-u-type="image" data-u-name="btnToggleSkin" src="../images/btnGoldSkin.svg" style="position:absolute;left:0px;top:0px;width:140px;height:54px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="btnToggleLabel" style="position:absolute;left:10px;top:12px;width:120px;height:30px;font-size:17px;font-weight:700;color:#ffb8d9;text-align:center;line-height:26px;z-index:2;">全景街区</div>
        </div>
      </div>

      <div data-u-type="div" data-u-name="powerBarRoot" style="position:absolute;left:405px;top:509px;width:360px;height:34px;background-color:rgba(0,0,0,0);z-index:18;">
        <div data-u-type="image" data-u-name="powerBgSkin" src="../images/powerBgSkin.svg" style="position:absolute;left:0px;top:0px;width:360px;height:34px;z-index:0;"></div>
        <div data-u-type="text" data-u-name="powerLabel" style="position:absolute;left:12px;top:4px;width:96px;height:26px;font-size:15px;font-weight:700;color:#ffe699;line-height:24px;z-index:2;">射门蓄力</div>
        <div data-u-type="image" data-u-name="powerFill" src="../images/powerFillSkin.svg" style="position:absolute;left:106px;top:9px;width:240px;height:16px;z-index:2;"></div>
      </div>

      <div data-u-type="div" data-u-name="radarPanel" style="position:absolute;left:150px;top:603px;width:280px;height:196px;background-color:rgba(0,0,0,0);z-index:12;">
        <div data-u-type="image" data-u-name="radarSkin" src="../images/radarSkin.svg" style="position:absolute;left:0px;top:0px;width:280px;height:196px;z-index:0;"></div>
        <div data-u-type="text" data-u-name="radarLabel" style="position:absolute;left:12px;top:8px;width:256px;height:24px;font-size:14px;font-weight:700;color:#ffe484;text-align:center;line-height:20px;z-index:2;">实况2D战术雷达 · 4-3-3</div>
{RADAR_DOTS}
      </div>

      <div data-u-type="div" data-u-name="npcDialogPanel" style="position:absolute;left:105px;top:1020px;width:960px;height:400px;background-color:rgba(0,0,0,0);z-index:30;">
        <div data-u-type="image" data-u-name="dialogBgSkin" src="../images/dialogPanelSkin.svg" style="position:absolute;left:0px;top:0px;width:960px;height:400px;z-index:0;"></div>
        <div data-u-type="text" data-u-name="npcNameText" style="position:absolute;left:32px;top:22px;width:620px;height:38px;font-size:24px;font-weight:700;color:#f8d264;line-height:34px;z-index:2;">卡洛斯主帅 · 墨西哥国家队战术教练</div>
        <div data-u-type="text" data-u-name="npcZoneBadge" style="position:absolute;left:664px;top:24px;width:140px;height:34px;font-size:17px;color:#7ef0d8;text-align:right;line-height:30px;z-index:2;">阿兹特克球场</div>
        <div data-u-type="button" data-u-name="closeDialogBtn" style="position:absolute;left:816px;top:18px;width:120px;height:44px;z-index:3;">
          <div data-u-type="image" data-u-name="closeDialogSkin" src="../images/btnRedSkin.svg" style="position:absolute;left:0px;top:0px;width:120px;height:44px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="closeDialogLabel" style="position:absolute;left:12px;top:8px;width:96px;height:28px;font-size:16px;font-weight:700;color:#ffffff;text-align:center;line-height:24px;z-index:2;">关闭</div>
        </div>
        <div data-u-type="text" data-u-name="npcBodyText" style="position:absolute;left:36px;top:82px;width:888px;height:132px;font-size:21px;color:#f3f7f5;line-height:31px;z-index:2;">欢迎来到2026美加墨世界杯揭幕战圣地阿兹特克球场！</div>
        <div data-u-type="button" data-u-name="opt1Btn" style="position:absolute;left:32px;top:232px;width:896px;height:46px;z-index:3;">
          <div data-u-type="image" data-u-name="opt1Skin" src="../images/btnEmeraldSkin.svg" style="position:absolute;left:0px;top:0px;width:896px;height:46px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="opt1Label" style="position:absolute;left:20px;top:8px;width:856px;height:30px;font-size:18px;font-weight:700;color:#ffe694;line-height:26px;z-index:2;">[1] 开启实况11v11全队切人对抗</div>
        </div>
        <div data-u-type="button" data-u-name="opt2Btn" style="position:absolute;left:32px;top:286px;width:896px;height:46px;z-index:3;">
          <div data-u-type="image" data-u-name="opt2Skin" src="../images/btnEmeraldSkin.svg" style="position:absolute;left:0px;top:0px;width:896px;height:46px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="opt2Label" style="position:absolute;left:20px;top:8px;width:856px;height:30px;font-size:18px;font-weight:700;color:#ffffff;line-height:26px;z-index:2;">[2] 进入点球大战特训</div>
        </div>
        <div data-u-type="button" data-u-name="opt3Btn" style="position:absolute;left:32px;top:340px;width:896px;height:46px;z-index:3;">
          <div data-u-type="image" data-u-name="opt3Skin" src="../images/btnEmeraldSkin.svg" style="position:absolute;left:0px;top:0px;width:896px;height:46px;z-index:0;"></div>
          <div data-u-type="text" data-u-name="opt3Label" style="position:absolute;left:20px;top:8px;width:856px;height:30px;font-size:18px;font-weight:700;color:#b8f5e8;line-height:26px;z-index:2;">[3] 领取阿兹特克射手悬赏</div>
        </div>
      </div>
    </div>
  </body>
</html>
"""


def main() -> None:
    inst = mc.discover_mexico_instance()
    ui_dir = mc.PREFAB_PATH / "assets/uis" / UI_ID
    html_dir = ui_dir / "html"
    img_dir = ui_dir / "images"
    html_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    for fname, content in SVGS.items():
        (img_dir / fname).write_text(content.strip() + "\n", encoding="utf-8")

    (html_dir / "1920x1080.html").write_text(LANDSCAPE_HTML, encoding="utf-8")
    (html_dir / "1170x2532.html").write_text(PORTRAIT_HTML, encoding="utf-8")

    chk = mc.run_awc(
        "authoring",
        "resource",
        "ui",
        "check",
        UI_ID,
        "--prefab",
        mc.PREFAB_ID,
        "--workspace-id",
        mc.WORKSPACE_ID,
        instance_id=inst,
    )
    print("UI check OK:", json.dumps(chk, ensure_ascii=False)[:500])

    arc = mc.run_awc(
        "authoring",
        "resource",
        "archive",
        UI_ID,
        "--kind",
        "ui",
        "--prefab",
        mc.PREFAB_ID,
        "--workspace-id",
        mc.WORKSPACE_ID,
        instance_id=inst,
    )
    data = arc.get("data", arc)
    uri = data.get("uri") or data.get("result", {}).get("uri")
    if not uri:
        res_json = json.loads((ui_dir / "package/resource.json").read_text(encoding="utf-8"))
        uri = res_json.get("uri")
    assert uri, f"Missing UI archive URI: {arc}"
    print("UI archived URI:", uri)

    req_id = f"mexico-ui-replace-{uuid.uuid4().hex[:8]}"
    js_file = mc.BUILD_DIR / f"{req_id}.js"
    js_code = f"""
const oldUi = await scene.nodes.query({{name: {{equals: "ui-worldcup-hud"}}}});
const oldHandles = (oldUi.items || []).map(i => i.handle);
if (oldHandles.length > 0) {{
  await scene.nodes.remove({{nodes: oldHandles}});
}}
const created = await scene.assets.instantiateUI({{resource: {json.dumps(uri)}, parent: "n3"}});
await scene.scripts.bind({{nodes: [created.root], script: "af40ee8b-8b7c-4b54-ac8a-ebd85927ca62"}});
return {{removedOld: oldHandles, uiRoot: created.root, uri: {json.dumps(uri)}}};
"""
    js_file.write_text(js_code.strip() + "\n", encoding="utf-8")
    rev = mc.current_revision(inst)
    updated = mc.run_awc(
        "authoring",
        "prefab",
        "execute",
        mc.PREFAB_ID,
        "--file",
        str(js_file),
        "--revision",
        rev,
        "--workspace-id",
        mc.WORKSPACE_ID,
        "--request-id",
        req_id,
        instance_id=inst,
    )
    (mc.BUILD_DIR / "phase6-pes-ui-receipt.json").write_text(
        json.dumps({"check": chk, "archive": arc, "execute": updated}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("Updated PES UI host:", json.dumps(updated["data"]["result"], ensure_ascii=False))


if __name__ == "__main__":
    main()
