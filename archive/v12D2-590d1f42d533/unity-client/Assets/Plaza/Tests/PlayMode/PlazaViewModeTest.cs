using System;
using System.Collections;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using ViewMode = Plaza.PlazaViewController.ViewMode;

namespace Plaza.Tests
{
    /// <summary>
    /// 俯瞰／斜め3Dの両視点で、画面座標からの選択（レイキャスト）・プレビュー・却下・採用を確認し、
    /// 編集前後とプレビュー中の切替で視点が維持されることを確認する。
    /// Input System のマウスイベント生成と IMGUI のボタン押下は対象外（PickAt を直接呼ぶ）。
    /// </summary>
    public class PlazaViewModeTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";

        static IEnumerator WaitIdle(PlazaApp app)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < 15f) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null;
        }

        static void Shot(Camera cam, string name)
        {
            var dir = Environment.GetEnvironmentVariable("PLAZA_SCREENSHOT_DIR");
            if (string.IsNullOrEmpty(dir)) return;
            Directory.CreateDirectory(dir);
            var rt = new RenderTexture(1000, 560, 24);
            cam.targetTexture = rt;
            cam.Render();
            RenderTexture.active = rt;
            var tex = new Texture2D(rt.width, rt.height, TextureFormat.RGB24, false);
            tex.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0);
            tex.Apply();
            cam.targetTexture = null;
            RenderTexture.active = null;
            File.WriteAllBytes(Path.Combine(dir, name + ".png"), tex.EncodeToPNG());
            UnityEngine.Object.Destroy(rt);
        }

        struct Pose
        {
            public Vector3 p; public Quaternion r; public bool ortho;
            public static Pose Of(Camera c) => new Pose { p = c.transform.position, r = c.transform.rotation, ortho = c.orthographic };
        }

        static void AssertPose(Pose expected, Camera c, string when)
        {
            Assert.That(Vector3.Distance(expected.p, c.transform.position), Is.LessThan(1e-4f), "camera moved: " + when);
            Assert.That(Quaternion.Angle(expected.r, c.transform.rotation), Is.LessThan(0.01f), "camera rotated: " + when);
            Assert.AreEqual(expected.ortho, c.orthographic, "projection changed: " + when);
        }

        static Vector2 ScreenOf(Camera cam, string id)
        {
            var po = PlazaSceneIO.FindObjects()[id];
            var center = po.transform.position + Vector3.up * po.dimensionsM.y * 0.5f;
            var sp = cam.WorldToScreenPoint(center);
            Assert.Greater(sp.z, 0f, id + " is behind camera");
            Assert.That(cam.pixelRect.Contains(sp), id + " is off screen: " + sp);
            return sp;
        }

        static Vector3 Pos(string id) => PlazaSceneIO.FindObjects()[id].transform.position;

        /// <summary>選択→提案→却下→提案→採用 を現在の視点で行い、各段階で視点不変を確認する。</summary>
        static IEnumerator EditCycle(PlazaApp app, Camera cam, string id, float dx, float dz, int expectedRevAfter, string tag)
        {
            var pose = Pose.Of(cam);
            var mode = app.view.Mode;
            Assert.AreEqual(id, app.PickAt(ScreenOf(cam, id)), $"{tag}: pick");
            var before = Pos(id);

            app.ProposeStructured(dx, dz);
            yield return WaitIdle(app);
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(1, app.GhostCount);
            Assert.That(Vector3.Distance(before, Pos(id)), Is.LessThan(1e-4f), $"{tag}: committed moved during preview");
            AssertPose(pose, cam, tag + " after propose");
            Shot(cam, tag + "_1_preview");

            app.SendFeedback("reject");
            yield return WaitIdle(app);
            Assert.AreEqual(0, app.GhostCount);
            Assert.That(Vector3.Distance(before, Pos(id)), Is.LessThan(1e-4f), $"{tag}: moved on reject");
            Assert.AreEqual(expectedRevAfter - 1, app.CommittedRevision);
            AssertPose(pose, cam, tag + " after reject");

            // 却下後も選択は残る。選択し直しも画面座標から
            Assert.AreEqual(id, app.PickAt(ScreenOf(cam, id)));
            app.ProposeStructured(dx, dz);
            yield return WaitIdle(app);
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual(expectedRevAfter, app.CommittedRevision, app.StatusText);
            Assert.That(Vector3.Distance(before + new Vector3(dx, 0, dz), Pos(id)), Is.LessThan(1e-4f), $"{tag}: accept");
            Assert.AreEqual(mode, app.view.Mode, tag + ": view mode changed by edit");
            AssertPose(pose, cam, tag + " after accept");
            Shot(cam, tag + "_2_accepted");
        }

        [UnityTest]
        public IEnumerator BothViewsSelectPreviewAcceptReject()
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success) Assert.Fail("Python server not running at " + Url + "（サーバ未起動は失敗として扱う）");
            }
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            Assert.IsNotNull(app.view, "view controller not attached");
            var cam = app.viewCamera;
            Assert.AreEqual(ViewMode.TopDown, app.view.Mode);
            Assert.IsTrue(cam.orthographic);

            app.StartSession();
            yield return WaitIdle(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);

            // 俯瞰: bench-001 を +x2m
            yield return EditCycle(app, cam, "bench-001", 2f, 0f, 1, "topdown");

            // 斜め3D へ切替: 透視投影・斜め下向き
            app.view.SetMode(ViewMode.Oblique);
            Assert.IsFalse(cam.orthographic);
            var fwd = cam.transform.forward;
            Assert.That(fwd.y, Is.LessThan(-0.2f).And.GreaterThan(-0.95f), "oblique pitch");
            Assert.That(fwd.z, Is.GreaterThan(0.3f), "oblique looks north (+z)");
            Assert.That(Vector3.Dot(cam.transform.right, Vector3.right), Is.GreaterThan(0.99f), "screen right = +x");
            Shot(cam, "oblique_0_initial");

            // 斜め3D: 別の物体 bench-002 を −z2m
            yield return EditCycle(app, cam, "bench-002", 0f, -2f, 2, "oblique");

            // プレビュー中に視点を切り替えてもプレビューが残り、採用できる
            Assert.AreEqual("tree-001", app.PickAt(ScreenOf(cam, "tree-001")));
            app.ProposeStructured(0f, 2f);
            yield return WaitIdle(app);
            Assert.AreEqual(1, app.GhostCount);
            app.view.SetMode(ViewMode.TopDown);
            yield return null;
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase);
            Assert.AreEqual(1, app.GhostCount);
            Assert.AreEqual("tree-001", app.PickAt(ScreenOf(cam, "tree-001")), "pick after switching during preview");
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual(3, app.CommittedRevision, app.StatusText);
            Assert.AreEqual(ViewMode.TopDown, app.view.Mode);

            // 再読込でも視点は変わらない
            var pose = Pose.Of(cam);
            app.Resync();
            yield return WaitIdle(app);
            AssertPose(pose, cam, "after resync");
            Debug.Log("[PlazaViewMode] final status: " + app.StatusText);
        }
    }
}
