using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Plaza.EditorTools
{
    /// <summary>MVP用の広場シーンを生成する。初期配置は doc/examples/scene.example.json と同じ。</summary>
    public static class PlazaSceneBuilder
    {
        public const string ScenePath = "Assets/Scenes/PlazaMVP.unity";
        const string MatDir = "Assets/Plaza/Materials";

        struct Spec
        {
            public string id, type; public float x, z, yaw;
            public Spec(string id, string type, float x, float z, float yaw = 0) { this.id = id; this.type = type; this.x = x; this.z = z; this.yaw = yaw; }
        }

        // 寸法は python-backend/config/catalog.json（basic-three-v1）と一致させる
        static readonly Dictionary<string, Vector3> Dims = new Dictionary<string, Vector3>
        {
            { "tree", new Vector3(1f, 5f, 1f) },
            { "bench", new Vector3(2f, 1f, 0.8f) },
            { "stall", new Vector3(2f, 2.5f, 2f) },
        };

        static readonly Spec[] Initial =
        {
            new Spec("tree-001", "tree", 5, 5),
            new Spec("bench-001", "bench", 9, 5),
            new Spec("bench-002", "bench", 15, 7),
            new Spec("stall-001", "stall", 15, 2),
        };

        [MenuItem("Plaza/Build MVP Scene")]
        public static void Build()
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            var lightGo = new GameObject("Directional Light");
            var light = lightGo.AddComponent<Light>();
            light.type = LightType.Directional;
            light.shadows = LightShadows.Soft;   // 斜め3D視点で高さを読み取るため
            lightGo.transform.rotation = Quaternion.Euler(50f, -30f, 0f);

            var camGo = new GameObject("Main Camera") { tag = "MainCamera" };
            var cam = camGo.AddComponent<Camera>();
            cam.orthographic = true;
            cam.orthographicSize = 6.5f;
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.15f, 0.17f, 0.2f);
            // 固定俯瞰: 画面右=+x、画面上=+z。左側のUIパネル分だけ中心をずらす
            camGo.transform.position = new Vector3(7.5f, 30f, 5f);
            camGo.transform.rotation = Quaternion.Euler(90f, 0f, 0f);

            var ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
            ground.name = "Ground_20x10";
            ground.transform.position = new Vector3(10f, 0f, 5f);
            ground.transform.localScale = new Vector3(2f, 1f, 1f);
            ground.GetComponent<Renderer>().sharedMaterial = Mat("Ground", new Color(0.55f, 0.55f, 0.5f));

            var root = new GameObject("PlazaObjects");
            foreach (var s in Initial) CreateObject(root.transform, s);

            var view = camGo.AddComponent<PlazaViewController>();
            view.targetCamera = cam;
            var app = new GameObject("PlazaApp").AddComponent<PlazaApp>();
            app.viewCamera = cam;
            app.view = view;

            Directory.CreateDirectory(Path.GetDirectoryName(ScenePath));
            EditorSceneManager.SaveScene(scene, ScenePath);
            AddToBuildSettings();
            Debug.Log("[Plaza] Built " + ScenePath);
        }

        static void CreateObject(Transform parent, Spec s)
        {
            var d = Dims[s.type];
            var go = new GameObject(s.id);
            go.transform.SetParent(parent);
            go.transform.position = new Vector3(s.x, 0f, s.z);
            go.transform.rotation = Quaternion.Euler(0f, s.yaw, 0f);
            var po = go.AddComponent<PlazaObject>();
            po.objectId = s.id; po.typeId = s.type; po.dimensionsM = d;

            GameObject vis;
            if (s.type == "tree")
            {
                vis = GameObject.CreatePrimitive(PrimitiveType.Cylinder);   // 高さ2が基準
                vis.transform.localScale = new Vector3(d.x, d.y / 2f, d.z);
                vis.GetComponent<Renderer>().sharedMaterial = Mat("Tree", new Color(0.2f, 0.6f, 0.25f));
            }
            else
            {
                vis = GameObject.CreatePrimitive(PrimitiveType.Cube);
                vis.transform.localScale = d;
                vis.GetComponent<Renderer>().sharedMaterial = s.type == "bench"
                    ? Mat("Bench", new Color(0.55f, 0.35f, 0.2f))
                    : Mat("Stall", new Color(0.9f, 0.45f, 0.15f));
            }
            vis.name = "Visual";
            vis.transform.SetParent(go.transform, false);
            vis.transform.localPosition = new Vector3(0f, d.y / 2f, 0f);

            if (s.type == "bench")   // 前面(local +z)の目印
            {
                var front = GameObject.CreatePrimitive(PrimitiveType.Cube);
                front.name = "FrontMarker";
                Object.DestroyImmediate(front.GetComponent<Collider>());
                front.transform.SetParent(go.transform, false);
                front.transform.localPosition = new Vector3(0f, d.y + 0.01f, d.z / 2f - 0.1f);
                front.transform.localScale = new Vector3(d.x * 0.9f, 0.02f, 0.15f);
                front.GetComponent<Renderer>().sharedMaterial = Mat("Front", Color.white);
            }
        }

        static Material Mat(string name, Color c)
        {
            var path = $"{MatDir}/{name}.mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (m != null) return m;
            Directory.CreateDirectory(MatDir);
            var shader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            m = new Material(shader) { color = c };
            AssetDatabase.CreateAsset(m, path);
            return m;
        }

        static void AddToBuildSettings()
        {
            var list = new List<EditorBuildSettingsScene>(EditorBuildSettings.scenes);
            if (list.Exists(s => s.path == ScenePath)) return;
            list.Insert(0, new EditorBuildSettingsScene(ScenePath, true));
            EditorBuildSettings.scenes = list.ToArray();
        }

        /// <summary>batchmode 用: -executeMethod Plaza.EditorTools.PlazaSceneBuilder.BuildFromCommandLine</summary>
        public static void BuildFromCommandLine()
        {
            Build();
            AssetDatabase.SaveAssets();
        }
    }
}
