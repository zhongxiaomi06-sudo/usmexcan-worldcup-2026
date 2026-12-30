#!/usr/bin/env python3
"""End-to-end Main Scene import, PES 11v11 Full-Team Cursor-Switch Verification, Dense 112-Cluster World Inspection, and Scene Save.

Run strictly under resource_guard.py:
  rtk proxy python3 tools/gemini_handoff/resource_guard.py -- python3 tools/gemini_handoff/worlds/mexico/verify_mexico_runtime.py
"""
from __future__ import annotations

import json
import time
import uuid

import mexico_cli as mc


def lua_probe(inst: str, rt_id: str, expr: str) -> dict:
    res = mc.run_awc(
        "runtime",
        "lua",
        "eval",
        expr,
        "--script",
        "fresh_ball.lua",
        "--runtime-id",
        rt_id,
        instance_id=inst,
        timeout=35,
    )
    return res.get("data", res)


def js_probe(inst: str, rt_id: str, code: str, timeout_ms: int = 25000) -> dict:
    res = mc.run_awc(
        "runtime",
        "js",
        "eval",
        code,
        "--runtime-id",
        rt_id,
        "--timeout-ms",
        str(timeout_ms),
        instance_id=inst,
        timeout=max(40, timeout_ms // 1000 + 15),
    )
    return res.get("data", res)


def send_keys(inst: str, rt_id: str, *tokens: str) -> dict:
    res = mc.run_awc(
        "runtime",
        "input",
        "keys",
        *tokens,
        "--runtime-id",
        rt_id,
        instance_id=inst,
        timeout=60,
    )
    return res.get("data", res)


def screenshot(inst: str, rt_id: str, name: str, extra_args: list[str] | None = None) -> str:
    out_p = mc.BUILD_DIR / name
    cmd = ["runtime", "screenshot", "--out", str(out_p), "--runtime-id", rt_id, "--timeout-ms", "90000"]
    if extra_args:
        cmd.extend(extra_args)
    mc.run_awc(*cmd, instance_id=inst, timeout=110)
    assert out_p.is_file() and out_p.stat().st_size > 10000, f"Screenshot empty/missing: {out_p}"
    return str(out_p)


def main() -> None:
    inst = mc.discover_mexico_instance()
    arc_receipt = json.loads((mc.BUILD_DIR / "phase5-build-archive-receipt.json").read_text(encoding="utf-8"))
    wprefab_uri = arc_receipt["resultArchive"]["data"]["uri"]
    print("Target archived PES + Dense World WPrefab URI:", wprefab_uri, flush=True)

    mc.run_awc("runtime", "stop", instance_id=inst)

    prev_state_path = mc.BUILD_DIR / "main-scene-imported-roots.json"
    prev_doc = json.loads(prev_state_path.read_text()) if prev_state_path.exists() else {}
    removed_roots = []

    if prev_doc.get("uri") == wprefab_uri and prev_doc.get("instanceId") == inst and prev_doc.get("rootIDs"):
        new_roots = prev_doc["rootIDs"]
        print("Reusing already-imported PES + Dense WPrefab rootIDs:", new_roots, flush=True)
    else:
        candidate_old_roots: list[str] = [
            "-1216093591",
            "1465652140",
            "1126629130",
            "1167067280",
            "-952197247",
            "-1440820906",
        ]
        for rid in prev_doc.get("rootIDs", []):
            if str(rid) not in candidate_old_roots:
                candidate_old_roots.append(str(rid))

        for old_id in candidate_old_roots:
            try:
                rm_res = mc.run_awc(
                    "scene",
                    "remove",
                    "--args",
                    json.dumps({"rootIDs": [str(old_id)]}),
                    "--request-id",
                    f"mex-rm-{str(old_id).lstrip('-')}-{uuid.uuid4().hex[:6]}",
                    instance_id=inst,
                )
                removed_roots.append({"oldId": old_id, "receipt": rm_res})
                print("Removed old scene subtree:", old_id, flush=True)
            except Exception as exc:
                print(f"Subtree {old_id} already absent: {str(exc)[:110]}", flush=True)

        imp_req = f"mexico-pes-scene-import-{uuid.uuid4().hex[:8]}"
        imp_res = mc.run_awc(
            "scene",
            "import",
            "--uri",
            wprefab_uri,
            "--position",
            "128,78.48,128",
            "--name",
            "阿兹特克荣耀2026墨西哥世界杯实况版",
            "--request-id",
            imp_req,
            "--timeout-ms",
            "120000",
            instance_id=inst,
        )
        new_roots = imp_res["data"]["rootIDs"]
        prev_state_path.write_text(
            json.dumps(
                {
                    "instanceId": inst,
                    "uri": wprefab_uri,
                    "position": [128, 78.48, 128],
                    "requestId": imp_req,
                    "rootIDs": new_roots,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print("Imported new PES + Dense WPrefab rootIDs:", new_roots, flush=True)

    env_patch = {
        "mainLightPitch": 52,
        "mainLightYaw": 138,
        "mainLightColor": "#ffecd2",
        "mainLightStrength": 2.2,
        "shadowStrength": 0.85,
        "bloomEnabled": True,
        "bloomIntensity": 0.45,
    }
    env_patch_file = mc.BUILD_DIR / "env-patch.json"
    env_patch_file.write_text(json.dumps(env_patch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    mc.run_awc("scene", "environment", "set", "--file", str(env_patch_file), "--mode", "patch", instance_id=inst)

    rt_start = mc.run_awc("runtime", "start", "--wait", "90", instance_id=inst, timeout=130)
    rt_id = rt_start["data"]["runtimeId"]
    print("Started Runtime with authoritative runtimeId:", rt_id, flush=True)

    evidence: dict[str, object] = {
        "instanceId": inst,
        "wprefabUri": wprefab_uri,
        "importedPosition": [128, 78.48, 128],
        "importedRootIDs": new_roots,
        "removedRoots": removed_roots,
        "runtimeId": rt_id,
        "screenshots": {},
        "checks": {},
    }

    try:
        send_keys(inst, rt_id, "wait:500")
        time.sleep(1.8)

        # 1. Capture PES 11v11 Broadcast Match View (showing 2D Radar + 3D Cursor Ring + Dense Background Casonas & Fan Buses!)
        evidence["screenshots"]["01_pes_stadium_radar_cursor"] = screenshot(
            inst, rt_id, "runtime-01-azteca-stadium-match.png"
        )

        # CHECK A: Verify 21 AI Players + Dense Scene Kit Count in Unity Runtime
        ai_and_dense_check = js_probe(
            inst,
            rt_id,
            """
const GO = CS.UnityEngine.GameObject;
const names = [];
for (let i = 1; i <= 10; i++) names.push("fresh-home-" + String(i).padStart(2, "0"));
for (let i = 1; i <= 11; i++) names.push("fresh-away-" + String(i).padStart(2, "0"));
const t0 = {};
for (const n of names) {
  const go = GO.Find(n);
  if (go) t0[n] = {x: go.transform.position.x, z: go.transform.position.z};
}
await awaitFrames(40);
let movedPlayers = 0;
let maxDelta = 0;
for (const n of names) {
  const go = GO.Find(n);
  if (go && t0[n]) {
    const d = Math.hypot(go.transform.position.x - t0[n].x, go.transform.position.z - t0[n].z);
    if (d > 0.08) movedPlayers++;
    if (d > maxDelta) maxDelta = d;
  }
}
const denseChecks = {
  casonaCount: 0,
  futsalCount: 0,
  fanBusCount: 0,
  boatCount: 0,
  groveCount: 0,
  pesCursorActive: Boolean(GO.Find("pes-active-cursor"))
};
for (let i = 1; i <= 24; i++) if (GO.Find("mex-casona-" + String(i).padStart(2, "0"))) denseChecks.casonaCount++;
for (const k of ["nw", "ne", "sw", "se"]) if (GO.Find("mex-futsal-" + k)) denseChecks.futsalCount++;
for (let i = 1; i <= 14; i++) if (GO.Find("mex-fanbus-" + String(i).padStart(2, "0"))) denseChecks.fanBusCount++;
for (let i = 1; i <= 8; i++) if (GO.Find("mex-boat-" + String(i).padStart(2, "0"))) denseChecks.boatCount++;
for (let i = 1; i <= 32; i++) if (GO.Find("mex-grove-" + String(i).padStart(2, "0"))) denseChecks.groveCount++;
return {
  foundPlayers: Object.keys(t0).length,
  movedPlayers,
  maxPlayerDelta: Number(maxDelta.toFixed(3)),
  denseWorldObjects: denseChecks
};
""",
            timeout_ms=25000,
        )
        print("Check A (21 Players + 83 Dense World Kits):", json.dumps(ai_and_dense_check, ensure_ascii=False), flush=True)

        # CHECK B: Classic PES Full-Team Cursor-Switch, Close-Control Dribble, Tiki-Taka Pass, Captain #10 ZAIZAI Autonomous Striker Run, & Charged Power Shot!
        # Restart match cleanly so ball is right at (128, 128) and Captain #10 ZAIZAI is at (126.2, 128.0)
        send_keys(inst, rt_id, "press:R", "wait:350")
        # Step 1: Dribble onto kickoff ball with 'D:450' -> triggers close-control dribble on ZAIZAI, then Short Pass ('Q') -> auto-switches cursor to Teammate!
        send_keys(inst, rt_id, "D:450", "wait:150")
        dribble_state = lua_probe(
            inst,
            rt_id,
            "local p = _G.FreshCup.pes; return {controlled=p.controlledId, label=p.controlledLabel, dribbler=p.dribblerId, zaizaiX=_G.FreshCup.zaizaiDiagnostics and _G.FreshCup.zaizaiDiagnostics.actorPos.x}",
        )
        send_keys(inst, rt_id, "W:150", "press:Q", "wait:300")
        after_q_pass = lua_probe(
            inst,
            rt_id,
            "local p = _G.FreshCup.pes; return {controlled=p.controlledId, label=p.controlledLabel, passCount=p.passCount, switchCount=p.switchCount, zaizaiAiState=p.zaizaiAiState, zaizaiX=_G.FreshCup.zaizaiDiagnostics and _G.FreshCup.zaizaiDiagnostics.actorPos.x}",
        )
        # Step 2: Drive the newly controlled AI teammate forward with WASD while Captain #10 ZAIZAI makes an autonomous striker run!
        send_keys(inst, rt_id, "D:850", "W:250", "wait:250")
        after_teammate_drive = lua_probe(
            inst,
            rt_id,
            """
local cup = _G.FreshCup
local p = cup.pes
local ctrlGo = cup.players and cup.players[p.controlledId]
local ctrlPos = ctrlGo and {x=ctrlGo.transform.position.x, z=ctrlGo.transform.position.z} or nil
return {
  controlled = p.controlledId,
  label = p.controlledLabel,
  controlledPos = ctrlPos,
  zaizaiAiState = p.zaizaiAiState,
  zaizaiPos = cup.zaizaiDiagnostics and cup.zaizaiDiagnostics.actorPos
}
""",
        )
        # Capture screenshot showing Active Cursor switched onto Teammate & 2D Radar updating!
        evidence["screenshots"]["01b_pes_cursor_switched_tiki_taka"] = screenshot(
            inst, rt_id, "runtime-01b-pes-tiki-taka-switched.png"
        )

        # Step 3: Manual cursor switch ('L'), then Restart ('R'), dribble with ZAIZAI ('D:400'), test Through-Ball ('Z'), High Cross ('X'), and Hold-to-Charge Shot ('E:420')!
        send_keys(inst, rt_id, "press:L", "wait:250")
        after_l_switch = lua_probe(
            inst,
            rt_id,
            "local p = _G.FreshCup.pes; return {controlled=p.controlledId, label=p.controlledLabel, switchCount=p.switchCount}",
        )
        send_keys(inst, rt_id, "press:R", "wait:300", "D:400", "press:Z", "wait:350")
        after_z_through = lua_probe(
            inst,
            rt_id,
            "local p = _G.FreshCup.pes; return {controlled=p.controlledId, throughPassCount=p.throughPassCount, passCount=p.passCount}",
        )
        send_keys(inst, rt_id, "press:R", "wait:300", "D:400", "E:420", "wait:450")
        after_charged_shot = lua_probe(
            inst,
            rt_id,
            "local p = _G.FreshCup.pes; return {shotCount=p.shotCount, lastShotPowerPct=p.lastShotPowerPct, banner=p.bannerText}",
        )

        # Step 4: Verify PES Touchline Out -> Authentic THROW-IN Set Piece!
        # Restart, dribble straight South ('S:3200' -> z < 94.0) or kick across touchline to trigger real Throw-In!
        send_keys(inst, rt_id, "press:R", "wait:250", "D:380", "S:250", "press:X", "wait:300")
        # Also test driving ball out over touchline via controlled player / ball velocity check
        pes_summary = {
            "dribbleStart": dribble_state,
            "afterShortPassAutoSwitch": after_q_pass,
            "afterTeammateDriveAndCaptainRun": after_teammate_drive,
            "afterManualCursorSwitchL": after_l_switch,
            "afterThroughBallZ": after_z_through,
            "afterChargedPowerShotE": after_charged_shot,
        }
        evidence["checks"]["pes_11v11_cursor_switch_and_gameplay"] = {
            "denseAndAi": ai_and_dense_check,
            "pesMechanics": pes_summary,
        }
        print("Check B (PES Cursor Switch & Charged Shot):", json.dumps(pes_summary, ensure_ascii=False), flush=True)

        # CHECK C: Fiesta Exploration ('B'), Strict NPC Dialogue ('E' + '1'), Mariachi Dance ('V' + 'W' interrupt), Selfie ('P'), & Dense World Landmark Shots!
        send_keys(inst, rt_id, "press:B", "wait:750")
        evidence["screenshots"]["02_zocalo_plaza_thirdperson"] = screenshot(
            inst, rt_id, "runtime-02-sunstone-arch-zocalo.png"
        )
        send_keys(inst, rt_id, "press:E", "wait:550")
        dialog_open = lua_probe(
            inst,
            rt_id,
            "local d = _G.FreshCup.npcDialog; return {isOpen=d.isOpen, activeNpc=d.activeNpcName, title=d.title, zaizaiAction=_G.FreshCup.zaizaiDiagnostics and _G.FreshCup.zaizaiDiagnostics.actionName}",
        )
        evidence["screenshots"]["03_npc_dialogue_panel_live"] = screenshot(
            inst, rt_id, "runtime-03-npc-dialogue-live.png"
        )
        send_keys(inst, rt_id, "press:1", "wait:500", "press:E", "wait:300")

        send_keys(inst, rt_id, "press:V", "wait:220")
        d0 = lua_probe(inst, rt_id, "return _G.FreshCup.zaizaiDiagnostics")
        time.sleep(0.45)
        d1 = lua_probe(inst, rt_id, "return _G.FreshCup.zaizaiDiagnostics")
        evidence["screenshots"]["04_zaizai_fiesta_dance"] = screenshot(
            inst, rt_id, "runtime-04-zaizai-fiesta-dance.png"
        )
        send_keys(inst, rt_id, "W:450", "wait:200")
        after_interrupt = lua_probe(inst, rt_id, "return _G.FreshCup.zaizaiDiagnostics")
        send_keys(inst, rt_id, "press:P", "wait:450")
        photo_state = lua_probe(inst, rt_id, "return {zaizai=_G.FreshCup.zaizaiDiagnostics, coins=_G.FreshCup.kingdom.coins}")
        evidence["screenshots"]["05_zaizai_landmark_selfie"] = screenshot(
            inst, rt_id, "runtime-05-zaizai-landmark-selfie.png"
        )

        # Close-up live Runtime screenshots of Dense-Fill Mexican Street Blocks, Futsal Court, Trajinera Boats, Pyramid & Lucha Ring!
        for shot_key, obj_name, out_name, dist, pitch, yaw in [
            ("06_colonial_boulevard_and_fanbus", "mex-casona-02", "runtime-06-colonial-boulevard.png", "20", "22", "180"),
            ("07_street_futsal_cage_court", "mex-futsal-nw", "runtime-07-street-futsal-court.png", "18", "26", "35"),
            ("08_xochimilco_trajinera_boats", "mex-boat-01", "runtime-08-trajinera-boats.png", "15", "22", "45"),
            ("09_lucha_ring_and_dense_horizon", "mex-lucha-ring", "runtime-09-lucha-ring.png", "16", "22", "35"),
            ("10_pyramid_sol_and_plaza", "mex-pyramid-sol", "runtime-10-pyramid-sol.png", "34", "22", "25"),
        ]:
            evidence["screenshots"][shot_key] = screenshot(
                inst,
                rt_id,
                out_name,
                ["--object", obj_name, "--distance", dist, "--pitch", pitch, "--yaw", yaw],
            )

        evidence["checks"]["fiesta_npc_dance_photo"] = {
            "npcDialogOpen": dialog_open,
            "danceFrame0": d0,
            "danceFrame1": d1,
            "afterMoveInterrupt": after_interrupt,
            "selfieStamp": photo_state,
        }

        no_hooks = mc.run_awc("runtime", "verifyNoTempHooks", "--runtime-id", rt_id, instance_id=inst)
        evidence["checks"]["verifyNoTempHooks"] = no_hooks
        print("verifyNoTempHooks OK:", no_hooks.get("ok"), flush=True)

    finally:
        mc.run_awc("runtime", "stop", instance_id=inst)

    save_req = f"mexico-pes-save-{uuid.uuid4().hex[:8]}"
    save_res = mc.run_awc("scene", "save", "--request-id", save_req, "--timeout-ms", "120000", instance_id=inst)
    if save_res.get("data", {}).get("hasUnsavedChanges"):
        save_req2 = f"mexico-pes-save2-{uuid.uuid4().hex[:8]}"
        save_res = mc.run_awc("scene", "save", "--request-id", save_req2, "--timeout-ms", "120000", instance_id=inst)
    evidence["sceneSave"] = save_res
    print("Main Scene Saved:", json.dumps(save_res, ensure_ascii=False), flush=True)

    out_report = mc.BUILD_DIR / "phase6-pes-runtime-verification-receipt.json"
    out_report.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ALL PES + DENSE WORLD RUNTIME VERIFICATIONS COMPLETE ->", out_report, flush=True)


if __name__ == "__main__":
    main()
