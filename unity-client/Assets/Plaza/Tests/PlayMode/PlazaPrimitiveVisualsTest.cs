using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using NUnit.Framework;
using Plaza.Visuals;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace Plaza.Tests
{
    /// <summary>
    /// 新表示（primitive-visuals-v1）の互換性の確認。表示専用であること（Collect の JSON・ルート・dimensionsM・Collider が不変、
    /// 装飾に Collider・PlazaObject・Rigidbody が無い、外形の中に収まる）、選択色・プレビュー・採否・切替・再読込との両立を調べる。
    /// クリックは PlazaApp.PickAt（マウス押下時に Update が呼ぶ内部メソッド）で調べ、OS のマウス・キー操作そのものは対象外。
    /// プレビュー・採否・再読込は Python サーバ（PLAZA_SERVER_URL、rules/mock 構成）が要る。未起動なら失敗として扱う。
    /// 環境変数 PLAZA_SCREENSHOT_DIR があれば、同じ配置・同じ視点のカメラ画像（UI なし）を保存する。
    /// </summary>
    public class PlazaPrimitiveVisualsTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";
        static readonly string[] Ids = { "bench-001", "bench-002", "stall-001", "tree-001" };
        const float Eps = 1e-3f;

        [TearDown]
        public void BackToClassic() => PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Classic);   // 他のテストへモードを持ち越さない

        // ------------------------------------------------------------ 補助
        static IEnumerator Load()
        {
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            yield return null;
        }

        static IEnumerator RequireServer()
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success) Assert.Fail("Python server not running at " + Url + "（サーバ未起動は失敗として扱う）");
            }
        }

        static IEnumerator WaitIdle(PlazaApp app)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < 15f) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null;
        }

        static string V(Vector3 v) => $"({v.x:F4},{v.y:F4},{v.z:F4})";

        static string PathOf(Transform t, Transform root)
        {
            var parts = new List<string>();
            for (var c = t; c != null && c != root; c = c.parent) parts.Insert(0, c.name);
            return string.Join("/", parts);
        }

        static string CollectJson() => JsonUtility.ToJson(PlazaSceneIO.Collect());

        /// <summary>表示モードに依存してはいけないもの（ルート・寸法・従来の子・Collider）。</summary>
        static string GeometrySnapshot()
        {
            var sb = new StringBuilder();
            foreach (var kv in PlazaSceneIO.FindObjects().OrderBy(k => k.Key, StringComparer.Ordinal))
            {
                var t = kv.Value.transform;
                sb.Append($"{kv.Key}|{kv.Value.typeId}|{V(t.position)}|{V(t.eulerAngles)}|{V(t.localScale)}|{V(kv.Value.dimensionsM)}\n");
                foreach (var c in t.GetComponentsInChildren<Collider>(true))
                    sb.Append($"  C {PathOf(c.transform, t)}|{c.GetType().Name}|{c.enabled}|{c.isTrigger}|{c.gameObject.activeInHierarchy}|{V(c.bounds.center)}|{V(c.bounds.size)}\n");
                foreach (var tr in t.GetComponentsInChildren<Transform>(true))
                    if (tr != t && tr.GetComponentInParent<PlazaPrimitiveDecor>(true) == null)
                        sb.Append($"  T {PathOf(tr, t)}|{tr.gameObject.activeSelf}|{V(tr.localPosition)}|{V(tr.localEulerAngles)}|{V(tr.localScale)}\n");
            }
            return sb.ToString();
        }

        static PlazaPrimitiveDecor DecorOf(Transform root)
        {
            var all = root.GetComponentsInChildren<PlazaPrimitiveDecor>(true);
            Assert.AreEqual(1, all.Length, root.name + ": 装飾のまとまりは 1 つ");
            return all[0];
        }

        static void AssertModeApplied(Transform root, PlazaVisualMode mode, Dictionary<Renderer, bool> legacyOriginal)
        {
            var decor = DecorOf(root);
            foreach (var r in decor.DecorRenderers) Assert.AreEqual(mode == PlazaVisualMode.Primitive, r.enabled, root.name + "/" + r.name);
            foreach (var r in decor.LegacyRenderers)
            {
                Assert.IsTrue(r.gameObject.activeSelf, "従来の GameObject は無効化しない: " + r.name);
                bool want = mode == PlazaVisualMode.Primitive ? false : (legacyOriginal == null || legacyOriginal[r]);
                Assert.AreEqual(want, r.enabled, root.name + "/" + r.name);
            }
        }

        static Dictionary<Renderer, Color> ColorsOf(Transform root) =>
            root.GetComponentsInChildren<Renderer>(true).ToDictionary(r => r, r => r.sharedMaterial.color);

        static void AssertColors(Dictionary<Renderer, Color> want, string when)
        {
            foreach (var kv in want)
            {
                var c = kv.Key.sharedMaterial.color;
                Assert.That(Mathf.Abs(c.r - kv.Value.r) + Mathf.Abs(c.g - kv.Value.g) + Mathf.Abs(c.b - kv.Value.b), Is.LessThan(1e-4f),
                            $"{when}: {kv.Key.name} の色 {c} ≠ {kv.Value}");
            }
        }

        static void AssertAll(Transform root, Color want, string when)
        {
            foreach (var r in root.GetComponentsInChildren<Renderer>(true))
            {
                var c = r.sharedMaterial.color;
                Assert.That(Mathf.Abs(c.r - want.r) + Mathf.Abs(c.g - want.g) + Mathf.Abs(c.b - want.b), Is.LessThan(1e-4f), $"{when}: {r.name}");
            }
        }

        static Vector2 ScreenOf(Camera cam, PlazaObject po)
        {
            var s = cam.WorldToScreenPoint(po.transform.position + Vector3.up * po.dimensionsM.y * 0.5f);
            return new Vector2(s.x, s.y);
        }

        static void Shot(Camera cam, string name, int w = 1600, int h = 900)
        {
            var dir = Environment.GetEnvironmentVariable("PLAZA_SCREENSHOT_DIR");
            if (string.IsNullOrEmpty(dir)) return;
            Directory.CreateDirectory(dir);
            var rt = new RenderTexture(w, h, 24);
            var prev = cam.targetTexture;
            cam.targetTexture = rt;
            cam.Render();
            RenderTexture.active = rt;
            var tex = new Texture2D(w, h, TextureFormat.RGB24, false);
            tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
            tex.Apply();
            cam.targetTexture = prev;
            RenderTexture.active = null;
            File.WriteAllBytes(Path.Combine(dir, name + ".png"), tex.EncodeToPNG());
            UnityEngine.Object.Destroy(rt);
            UnityEngine.Object.Destroy(tex);
        }

        static int DecorCount() => UnityEngine.Object.FindObjectsByType<PlazaPrimitiveDecor>(FindObjectsInactive.Include, FindObjectsSortMode.None).Length;

        static int ManagerCount(Scene s) =>
            UnityEngine.Object.FindObjectsByType<PlazaPrimitiveVisuals>(FindObjectsInactive.Include, FindObjectsSortMode.None).Count(v => v.gameObject.scene == s);

        // ------------------------------------------------------------ 1〜4: 既定・JSON・幾何・装飾の構成
        [UnityTest]
        public IEnumerator DefaultClassic_DataAndGeometryUnchanged_DecorIsDisplayOnly()
        {
            yield return Load();
            Assert.AreEqual(PlazaVisualMode.Classic, PlazaPrimitiveVisuals.Mode, "既定は従来表示");
            var scene = SceneManager.GetActiveScene();
            Assert.AreEqual(1, ManagerCount(scene), "管理コンポーネントはシーンに 1 つ");
            var map = PlazaSceneIO.FindObjects();
            CollectionAssert.AreEquivalent(Ids, map.Keys);
            Assert.AreEqual(4, DecorCount());

            var legacyOriginal = new Dictionary<Renderer, bool>();
            foreach (var po in map.Values)
                foreach (var r in DecorOf(po.transform).LegacyRenderers) legacyOriginal[r] = r.enabled;
            foreach (var po in map.Values) AssertModeApplied(po.transform, PlazaVisualMode.Classic, legacyOriginal);

            string json0 = CollectJson(), geo0 = GeometrySnapshot();
            PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Primitive);
            yield return null;
            Assert.AreEqual(json0, CollectJson(), "Collect の JSON は表示切替で変わらない");
            Assert.AreEqual(geo0, GeometrySnapshot(), "ルート・dimensionsM・従来の子・Collider は表示切替で変わらない");
            foreach (var po in map.Values)
            {
                AssertModeApplied(po.transform, PlazaVisualMode.Primitive, legacyOriginal);
                var decor = DecorOf(po.transform);
                Assert.AreEqual(po.typeId, decor.TypeId);
                Assert.Greater(decor.DecorRenderers.Length, 3, po.objectId + ": 部品の組み合わせ");
                foreach (var tr in decor.GetComponentsInChildren<Transform>(true))
                {
                    Assert.IsNull(tr.GetComponent<Collider>(), "装飾に Collider は無い: " + tr.name);
                    Assert.IsNull(tr.GetComponent<PlazaObject>(), "装飾に PlazaObject は無い: " + tr.name);
                    Assert.IsNull(tr.GetComponent<Rigidbody>(), "装飾に Rigidbody は無い: " + tr.name);
                }
                var d = po.dimensionsM;
                foreach (var r in decor.DecorRenderers)
                {
                    Assert.AreEqual(ShadowCastingMode.On, r.shadowCastingMode, "新表示は影を落とす: " + r.name);
                    var b = r.GetComponent<MeshFilter>().sharedMesh.bounds;
                    for (int i = 0; i < 8; i++)
                    {
                        var corner = new Vector3((i & 1) == 0 ? b.min.x : b.max.x, (i & 2) == 0 ? b.min.y : b.max.y, (i & 4) == 0 ? b.min.z : b.max.z);
                        var l = po.transform.InverseTransformPoint(r.transform.TransformPoint(corner));
                        Assert.That(l.x, Is.InRange(-d.x / 2 - Eps, d.x / 2 + Eps), $"{po.objectId}/{r.name} x");
                        Assert.That(l.y, Is.InRange(-Eps, d.y + Eps), $"{po.objectId}/{r.name} y");
                        Assert.That(l.z, Is.InRange(-d.z / 2 - Eps, d.z / 2 + Eps), $"{po.objectId}/{r.name} z");
                    }
                }
            }
            // ベンチの正面は local +z（座面は前寄り、背もたれは後方）
            var bench = DecorOf(map["bench-001"].transform);
            float seatZ = bench.DecorRenderers.Where(r => r.name.StartsWith("SeatSlat")).Average(r => r.transform.localPosition.z);
            float backZ = bench.DecorRenderers.Where(r => r.name.StartsWith("BackSlat")).Average(r => r.transform.localPosition.z);
            Assert.Greater(seatZ, backZ, "背もたれは座面より後方（-z）");

            PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Classic);
            yield return null;
            Assert.AreEqual(json0, CollectJson());
            Assert.AreEqual(geo0, GeometrySnapshot());
            foreach (var po in map.Values)
            {
                AssertModeApplied(po.transform, PlazaVisualMode.Classic, legacyOriginal);
                foreach (var r in DecorOf(po.transform).DecorRenderers) Assert.IsFalse(r.enabled, "従来表示では新表示の影も出ない（Renderer ごと無効）");
            }
        }

        // ------------------------------------------------------------ 5・6・8: クリック選択と選択色（サーバ不要）
        [UnityTest]
        public IEnumerator PickAndSelectionColors_InBothModesAndViews()
        {
            yield return Load();
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            var cam = app.viewCamera;
            var map = PlazaSceneIO.FindObjects();
            var original = map.Values.ToDictionary(po => po.objectId, po => ColorsOf(po.transform));
            foreach (var mode in new[] { PlazaVisualMode.Classic, PlazaVisualMode.Primitive })
                foreach (var view in new[] { PlazaViewController.ViewMode.TopDown, PlazaViewController.ViewMode.Oblique })
                {
                    PlazaPrimitiveVisuals.SetMode(mode);
                    app.view.SetMode(view);
                    yield return null;
                    foreach (var id in Ids)
                    {
                        var po = map[id];
                        Assert.AreEqual(id, app.PickAt(ScreenOf(cam, po)), $"{mode}/{view}: {id} をクリック位置で選べる");
                        AssertAll(po.transform, app.selectedColor, $"{mode}/{view} 選択中 {id}");
                        foreach (var other in Ids.Where(x => x != id)) AssertColors(original[other], $"{mode}/{view} 非選択 {other}");
                    }
                    app.Select(null);
                    foreach (var id in Ids) AssertColors(original[id], $"{mode}/{view} 解除後 {id}");
                }
            // 選択中に切替を挟んでも、選択と色が残留しない
            PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Classic);
            app.Select("stall-001");
            PlazaPrimitiveVisuals.Toggle();
            yield return null;
            Assert.AreEqual("stall-001", app.SelectedId);
            AssertAll(map["stall-001"].transform, app.selectedColor, "選択中に新表示へ");
            PlazaPrimitiveVisuals.Toggle();
            app.Select("bench-002");
            AssertColors(original["stall-001"], "選択を移した後の元の物体");
            PlazaPrimitiveVisuals.Toggle();
            app.Select(null);
            foreach (var id in Ids) AssertColors(original[id], "切替を挟んだ解除の後 " + id);
            Assert.IsNull(app.SelectedId);
            // 空き地のクリックは選択解除（装飾が当たり判定を持たない）
            app.view.SetMode(PlazaViewController.ViewMode.TopDown);
            yield return null;
            var empty = cam.WorldToScreenPoint(new Vector3(2f, 0f, 9f));
            Assert.IsNull(app.PickAt(new Vector2(empty.x, empty.y)));
        }

        // ------------------------------------------------------------ 7・8: プレビュー・却下・採用と、提示中の切替
        [UnityTest]
        public IEnumerator PreviewRejectAccept_WithModeSwitchDuringPreview()
        {
            yield return RequireServer();
            yield return Load();
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            var cam = app.viewCamera;
            var mgr = PlazaPrimitiveVisuals.Current;
            Assert.IsNotNull(mgr);
            int built = mgr.BuiltCount;
            app.StartSession();
            yield return WaitIdle(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            var bench = PlazaSceneIO.FindObjects()["bench-001"];
            var original = ColorsOf(bench.transform);
            float x0 = bench.transform.position.x;
            string json0 = CollectJson();

            PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Primitive);
            app.Select("bench-001");
            app.view.SetMode(PlazaViewController.ViewMode.Oblique);
            yield return null;
            Shot(cam, "cmp_primitive_oblique_selected");
            app.view.SetMode(PlazaViewController.ViewMode.TopDown);
            yield return null;
            Shot(cam, "cmp_primitive_topdown_selected");

            app.Utterance = "少し右へ動かして";
            app.ProposeUtterance();
            yield return WaitIdle(app);
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(1, app.GhostCount);
            var ghost = GameObject.Find("Preview_bench-001");
            Assert.IsNotNull(ghost);
            Assert.IsNull(ghost.GetComponent<PlazaObject>(), "ゴーストは確定物体として登録しない");
            Assert.AreEqual(0, ghost.GetComponentsInChildren<Collider>(true).Length);
            Assert.AreEqual(1, ghost.GetComponentsInChildren<PlazaPrimitiveDecor>(true).Length, "ゴーストの装飾は複製された 1 つだけ（二重生成なし）");
            Assert.AreEqual(built, mgr.BuiltCount, "ゴーストに装飾を新しく作らない");
            Assert.AreEqual(4, DecorCount() - 1);
            AssertAll(ghost.transform, app.ghostColor, "プレビュー色");
            Assert.AreEqual(x0, bench.transform.position.x, 1e-4, "プレビューで確定物体は動かない");
            Assert.AreEqual(json0, CollectJson(), "プレビューで確定配置の JSON は変わらない");
            var ghostDecor = ghost.GetComponentInChildren<PlazaPrimitiveDecor>(true);
            foreach (var r in ghostDecor.DecorRenderers) Assert.IsTrue(r.enabled);
            foreach (var r in ghostDecor.LegacyRenderers) Assert.IsFalse(r.enabled);
            Shot(cam, "cmp_primitive_topdown_preview");
            app.view.SetMode(PlazaViewController.ViewMode.Oblique);
            yield return null;
            Shot(cam, "cmp_primitive_oblique_preview");

            // 提示中の切替: 確定物体とゴーストの両方へ反映し、色・選択・提示中の状態は変えない
            PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Classic);
            yield return null;
            foreach (var r in ghostDecor.DecorRenderers) Assert.IsFalse(r.enabled);
            foreach (var r in ghostDecor.LegacyRenderers) Assert.IsTrue(r.enabled, "ゴーストも従来表示へ戻る: " + r.name);
            AssertAll(ghost.transform, app.ghostColor, "切替後もプレビュー色");
            AssertAll(bench.transform, app.selectedColor, "切替後も選択色");
            Assert.AreEqual("bench-001", app.SelectedId);
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase);
            Assert.AreEqual(1, app.GhostCount);
            Shot(cam, "cmp_classic_oblique_preview");
            PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Primitive);
            yield return null;

            // 却下: ゴーストと参照が残らない
            app.SendFeedback("reject");
            yield return WaitIdle(app);
            Assert.AreEqual(PlazaApp.Phase.Idle, app.CurrentPhase);
            Assert.AreEqual(0, app.GhostCount);
            Assert.IsNull(GameObject.Find("Preview_bench-001"));
            Assert.AreEqual(4, DecorCount(), "却下の後にゴーストの装飾が残らない");
            Assert.AreEqual(0, app.CommittedRevision);
            Assert.AreEqual(json0, CollectJson());

            // 採用: 確定物体が動き、装飾もルートと一緒に動く
            app.ProposeStructured(2, 0);
            yield return WaitIdle(app);
            Assert.AreEqual(1, app.GhostCount, app.StatusText);
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual(1, app.CommittedRevision, app.StatusText);
            Assert.AreEqual(0, app.GhostCount);
            Assert.AreEqual(x0 + 2f, bench.transform.position.x, 1e-4);
            Assert.AreEqual(4, DecorCount());
            var decor = DecorOf(bench.transform);
            Assert.AreEqual(bench.transform.position.x, decor.transform.position.x, 1e-4);
            Assert.AreEqual(mgr.BuiltCount, built);
            app.Select(null);
            AssertColors(original, "採用・解除の後の元の配色");
            Assert.AreEqual(PlazaVisualMode.Primitive, PlazaPrimitiveVisuals.Mode, "採否は表示モードを変えない");
        }

        // ------------------------------------------------------------ 9: 繰り返しの切替、セッション再開始、シーン再読込
        [UnityTest]
        public IEnumerator RepeatedToggle_SessionRestart_SceneReload_NoDuplicates()
        {
            yield return RequireServer();
            yield return Load();
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            for (int i = 0; i < 11; i++) { PlazaPrimitiveVisuals.Toggle(); yield return null; }
            Assert.AreEqual(PlazaVisualMode.Primitive, PlazaPrimitiveVisuals.Mode);
            Assert.AreEqual(4, DecorCount());
            foreach (var po in PlazaSceneIO.FindObjects().Values) DecorOf(po.transform);

            app.StartSession();
            yield return WaitIdle(app);
            app.StartSession();          // セッションの再開始（シーンはそのまま）
            yield return WaitIdle(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            Assert.AreEqual(4, DecorCount());
            Assert.AreEqual(1, ManagerCount(SceneManager.GetActiveScene()));

            var oldMgr = PlazaPrimitiveVisuals.Current;
            var oldMat = DecorOf(PlazaSceneIO.FindObjects()["tree-001"].transform).DecorRenderers[0].sharedMaterial;
            app.ResetAndStart("explicit_state", "explicit_retained_delta");      // シーン再読込＋新規セッション
            PlazaApp app2 = null;
            for (int i = 0; i < 300 && (app2 == null || app2 == app); i++) { yield return null; app2 = UnityEngine.Object.FindFirstObjectByType<PlazaApp>(); }
            Assert.IsNotNull(app2);
            Assert.AreNotSame(app, app2);
            yield return WaitIdle(app2);
            yield return null;
            Assert.IsNotNull(app2.SessionId, app2.StatusText);
            Assert.IsTrue(oldMgr == null, "旧シーンの管理コンポーネントは破棄される");
            Assert.IsTrue(oldMat == null, "旧シーンで生成したマテリアルは破棄される");
            Assert.AreEqual(1, ManagerCount(SceneManager.GetActiveScene()), "再読込後も 1 つ");
            Assert.AreEqual(4, DecorCount(), "再読込後に重複・残留なし");
            Assert.AreEqual(PlazaVisualMode.Primitive, PlazaPrimitiveVisuals.Mode, "同じ Play 中の再読込ではモードを保つ");
            foreach (var po in PlazaSceneIO.FindObjects().Values) AssertModeApplied(po.transform, PlazaVisualMode.Primitive, null);
            PlazaPrimitiveVisuals.SetMode(PlazaVisualMode.Classic);
            yield return null;
            foreach (var po in PlazaSceneIO.FindObjects().Values) AssertModeApplied(po.transform, PlazaVisualMode.Classic, null);
        }

        // ------------------------------------------------------------ 画像: 同じ配置・同じ視点の比較（カメラ画像、UI なし）
        [UnityTest]
        public IEnumerator CaptureComparisonImages()
        {
            if (string.IsNullOrEmpty(Environment.GetEnvironmentVariable("PLAZA_SCREENSHOT_DIR"))) { Debug.Log("[PlazaVisuals] PLAZA_SCREENSHOT_DIR 未設定のため画像は撮らない"); yield break; }
            yield return Load();
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            var cam = app.viewCamera;
            foreach (var mode in new[] { PlazaVisualMode.Classic, PlazaVisualMode.Primitive })
                foreach (var view in new[] { PlazaViewController.ViewMode.TopDown, PlazaViewController.ViewMode.Oblique })
                {
                    PlazaPrimitiveVisuals.SetMode(mode);
                    app.view.SetMode(view);
                    yield return null;
                    Shot(cam, $"cmp_{(mode == PlazaVisualMode.Classic ? "classic" : "primitive")}_{(view == PlazaViewController.ViewMode.TopDown ? "topdown" : "oblique")}");
                }
        }
    }
}
