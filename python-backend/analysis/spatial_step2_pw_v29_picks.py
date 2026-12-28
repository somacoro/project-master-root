"""D0〜D3 で選ばれた配置を、直前の案と並べた図（pw-dev-v29）。保存した候補の操作を直前の案に当て、保存済みの物理キーと一致することを確かめてから、公開の配置図と同じ様式で描く。送信しない。

  PLAZA_API_DISABLED=1 python analysis/spatial_step2_pw_v29_picks.py <反復> <k> [RP|MC]   → figures/picks_r<反復>_P00<k>_<系統>.png
"""
import json
import lzma
import os
import sys
from pathlib import Path

os.environ["PLAZA_API_DISABLED"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
_A = sys.argv[:]
sys.argv = sys.argv[:1]
import spatial_step2_pw_v29_figs as FG  # noqa: E402
import spatial_step2_pw_v29_lib as M  # noqa: E402
import spatial_step2_pw_v29_measure as MS  # noqa: E402
from plaza_backend.consensus_w import candidates as CA  # noqa: E402
from plaza_backend.consensus_w import scene_w as SW  # noqa: E402

sys.argv = _A
EN, OPK = MS.SM.EN, MS.MT28.OPK
FIG = M.RUN29 / "figures"
NAMES = {1: [("surf_paved|geo:中央", "中央の舗装", "㎡"), ("lawn_area|use:R_lawn_c", "中央の芝生", "㎡")], 2: [("lawn_area|use:R_lawn_c", "中央の芝生", "㎡"), ("surf_paved|geo:中央", "中央の舗装", "㎡")]}


def key(o):
    return "|".join(str(o[q]) for q in OPK if o.get(q) is not None)


def slot_key(s):
    """追加する物の番号は時点で変わるので、種類と置き場所だけで引く。"""
    a = s.split("|")
    return "|".join(a[:3]) if a[0] == "add_object" else s


def books(E, st, k, want):
    """操作の記号 → 座標つきの操作。小さい時点（第 2 案）の候補から引き、足りない時だけその時点を列挙する。"""
    out = {}
    for j in dict.fromkeys((2, k)):
        if all(slot_key(w) in out for w in want):
            break
        base = next(p for p in st["proposals"] if p["proposal_id"] == f"P{j - 1:03d}")
        for c in EN.enumerate21(E, base["state"], base["proposal_id"])[0]:
            for o in c["ops"]:
                out.setdefault(slot_key(key(o)), o)
    return out


def main(r, k, system):
    st, E, tag = MS.state_of(r), EN.env21("CS2"), f"r{r}_P{k:03d}"
    rep = M.V.load(M.latest(M.RUN29 / "v3" / f"replay_{tag}.json"))["systems"][system]
    cd = json.loads(lzma.open(MS.OUT / f"{tag}_cands.json.xz").read())
    ph = dict(zip(cd["cand_id"], cd["physical_key"]))
    base = next(p for p in st["proposals"] if p["proposal_id"] == f"P{k - 1:03d}")
    L = rep["layouts"]
    bk = books(E, st, k, [o for x in L.values() for o in x["ops"]])
    tmp = M.TMP / "picks" / f"{tag}_{system}"
    rd = EN.make_render21(E, tmp, "p")
    groups = {}
    for s in ("base", "D0", "D1", "D2", "D3"):
        groups.setdefault(L[s]["cand_id"], []).append(s)
    items = []
    for cid, ss in groups.items():
        x = L[ss[0]]
        ops = []
        for w in x["ops"]:
            o = dict(bk[slot_key(w)])
            if o["op"] == "add_object":
                o["id"] = w.split("|")[-1]
            ops.append(o)
        new, log = SW.apply_edits(E["sc"], SW.State.from_json(base["state"]), ops)
        assert all(q["result"] == "applied" for q in log), log
        assert CA.physical_key(new) == ph[cid], (cid, CA.physical_key(new), ph[cid])        # 保存した候補と同じ配置か
        row = rd(new.to_json(), cid)
        label = "直前の案" if ss[0] == "base" else "・".join(ss) + " の選択" + ("（直前の案のまま）" if "base" in ss else "")
        q = "　".join(f"{n} {x['raw'][nm]:g} {u}" for nm, n, u in NAMES[r])
        items.append((f"{label}\n{'、'.join(short(o) for o in ops) or '変更なし'}\n{q}", tmp / row["path"]))
    plt = FG.plt_()
    fig, ax = plt.subplots(1, len(items), figsize=(4.4 * len(items), 5.4), squeeze=False)
    for a, (t, p) in zip(ax.flat, items):
        a.axis("off")
        a.set_title(t, fontsize=9, loc="left", color=FG.INK)
        a.imshow(plt.imread(p))
    fig.suptitle(f"反復 {r}・第 {k} 案の選択（{'当時の読みのまま' if system == 'RP' else '公開の発話から直した読み'}）　v28 の履歴での事後の比較", fontsize=11, x=.01, ha="left", color=FG.INK)
    fig.tight_layout(rect=(0, 0, 1, .95))
    FIG.mkdir(parents=True, exist_ok=True)
    p = FG.free(FIG / f"picks_{tag}_{system}.png")
    fig.savefig(p, dpi=130)
    print(p)


def short(o):
    n = {"tree": "新しい木", "table": "机", "bench": "ベンチ", "roof": "屋根", "stage": "ステージ"}
    if o["op"] == "add_object":
        return n.get(o["type"], o["type"]) + "を追加"
    if o["op"] == "remove_object":
        return "撤去"
    if o["op"] == "set_region_variant":
        return ("芝生" if "lawn" in str(o["id"]) else "舗装") + "の形を変える"
    return o["op"]


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2:
        raise SystemExit(__doc__)
    main(int(a[0]), int(a[1]), a[2] if len(a) > 2 else "RP")
