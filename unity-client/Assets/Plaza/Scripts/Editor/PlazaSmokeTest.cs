using System;
using System.Threading;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Networking;

namespace Plaza.EditorTools
{
    /// <summary>
    /// Unity の C# 経路（シーン取得→DTO→HTTP→JSON解析→シーン反映）を Python サーバに対して確認する。
    /// 画面操作(IMGUI/クリック)は対象外。Pythonサーバを先に起動しておく。
    /// batchmode: -executeMethod Plaza.EditorTools.PlazaSmokeTest.RunFromCommandLine
    /// </summary>
    public static class PlazaSmokeTest
    {
        static PlazaApiClient api;

        [MenuItem("Plaza/Run Smoke Test (needs Python server)")]
        public static void RunMenu() => Debug.Log(Run() ? "[PlazaSmoke] PASS" : "[PlazaSmoke] FAIL");

        public static void RunFromCommandLine()
        {
            bool ok = false;
            try { ok = Run(); }
            catch (Exception e) { Debug.LogError("[PlazaSmoke] exception: " + e); }
            Debug.Log(ok ? "[PlazaSmoke] PASS" : "[PlazaSmoke] FAIL");
            EditorApplication.Exit(ok ? 0 : 1);
        }

        static T Call<T>(string method, string path, object body)
        {
            using (var req = api.BuildRequest(method, path, body))
            {
                var op = req.SendWebRequest();
                var deadline = DateTime.UtcNow.AddSeconds(15);
                while (!op.isDone)
                {
                    if (DateTime.UtcNow > deadline) throw new TimeoutException(path);
                    Thread.Sleep(10);
                }
                T result = default; string err = null;
                PlazaApiClient.Complete<T>(req, (r, e) => { result = r; err = e; });
                if (err != null) throw new Exception(err);
                Debug.Log($"[PlazaSmoke] {method} {path} -> {req.downloadHandler.text.Substring(0, Math.Min(200, req.downloadHandler.text.Length))}");
                return result;
            }
        }

        static bool Check(bool cond, string msg)
        {
            Debug.Log((cond ? "[PlazaSmoke] ok   " : "[PlazaSmoke] NG   ") + msg);
            return cond;
        }

        static float BenchX() => PlazaSceneIO.FindObjects()["bench-001"].transform.position.x;

        public static bool Run()
        {
            EditorSceneManager.OpenScene(PlazaSceneBuilder.ScenePath);
            var url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";
            api = new PlazaApiClient(url);
            bool ok = true;

            var scene = PlazaSceneIO.Collect();
            ok &= Check(scene.objects.Length == 4, $"collected {scene.objects.Length} objects");
            float x0 = BenchX();

            var created = Call<CreateSessionResponse>("POST", "/sessions", new CreateSessionRequest { scene = scene });
            ok &= Check(created.status == "ok" && created.scene.scene_revision == 0, "session created " + created.session_id);
            var sid = created.session_id;

            // 1) 発話→モック解釈→プレビュー→却下
            var p1 = Call<ProposeResponse>("POST", $"/sessions/{sid}/proposals", new ProposeRequest
            {
                request_id = PlazaApiClient.NewRequestId(), base_scene_revision = 0,
                utterance = "少し右へ動かして", selected_ids = new[] { "bench-001" },
            });
            ok &= Check(p1.status == "proposed" && p1.proposal.changed_object_ids.Length == 1, "proposal 1: " + p1.proposal?.description);
            var rej = Call<FeedbackResponse>("POST", $"/sessions/{sid}/feedback", new FeedbackRequest
            { request_id = PlazaApiClient.NewRequestId(), proposal_id = p1.proposal.proposal_id, decision = "reject" });
            ok &= Check(rej.status == "ok" && rej.scene_revision == 0, "reject keeps revision 0");
            PlazaSceneIO.Apply(rej.scene);
            ok &= Check(Mathf.Approximately(BenchX(), x0), $"after reject bench x = {BenchX()} (orig {x0})");

            // 2) 構造化移動指示→プレビュー→採用
            var p2 = Call<ProposeResponse>("POST", $"/sessions/{sid}/proposals", new ProposeStructuredRequest
            {
                request_id = PlazaApiClient.NewRequestId(), base_scene_revision = 0, selected_ids = new[] { "bench-001" },
                intent = new MoveIntentDto { resolved_target_ids = new[] { "bench-001" }, delta_m = new Vec3Dto { x = 2 } },
            });
            ok &= Check(p2.status == "proposed", "proposal 2 (structured): " + p2.proposal?.description);
            var fb = new FeedbackRequest { request_id = PlazaApiClient.NewRequestId(), proposal_id = p2.proposal.proposal_id, decision = "accept" };
            var acc = Call<FeedbackResponse>("POST", $"/sessions/{sid}/feedback", fb);
            ok &= Check(acc.status == "ok" && acc.scene_revision == 1, "accept -> revision 1");
            fb.request_id = PlazaApiClient.NewRequestId();
            var acc2 = Call<FeedbackResponse>("POST", $"/sessions/{sid}/feedback", fb);
            ok &= Check(acc2.scene_revision == 1 && acc2.duplicate, "re-sent accept does not double-commit");

            // 3) 確定状態の再読込と反映
            var st = Call<StateResponse>("GET", $"/sessions/{sid}/state", null);
            ok &= Check(st.scene.scene_revision == 1, "state revision 1");
            PlazaSceneIO.Apply(st.scene);
            ok &= Check(Mathf.Approximately(BenchX(), x0 + 2f), $"after accept bench x = {BenchX()}");

            // シーンファイルは保存しない（確定状態の正はPython側の保存）
            EditorSceneManager.OpenScene(PlazaSceneBuilder.ScenePath);
            return ok;
        }
    }
}
