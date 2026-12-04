using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

namespace Plaza.Visuals
{
    /// <summary>表示モード。Classic が従来の見た目（Play 開始・アプリ起動時の既定）。</summary>
    public enum PlazaVisualMode { Classic, Primitive }

    /// <summary>
    /// 標準プリミティブの組み合わせによる新表示（primitive-visuals-v1）。表示専用で、研究上の幾何・当たり判定・処理は変えない。
    /// - 導入: PlazaApp を含むシーンの読み込み時に、このコンポーネントを持つ GameObject を実行時に 1 つだけ作る（シーンファイルは変えない）。
    /// - 生成: 確定物体（PlazaObject）のルート直下に "PrimitiveVisual"（PlazaPrimitiveDecor）を作り、MeshFilter／MeshRenderer だけで部品を組む。
    ///   Collider・PlazaObject・Rigidbody は付けない。寸法は各物体の dimensionsM から決め、その計算用外形の中に収める。
    /// - 切替: F8（Input System、toggleKey で変更可）または SetMode/Toggle。Renderer.enabled だけを操作する。
    ///   従来の Visual・FrontMarker の GameObject・Collider は無効化しない。従来表示へ戻すと生成時点の enabled を復元する。
    /// - 既定: Play 開始・アプリ起動ごとに Classic（静的状態を SubsystemRegistration で初期化）。同じ Play 中のシーン再読込ではモードを保つ。
    ///   表示モードは研究用の設定 JSON・保存 JSON に入れない。
    /// - 色: 新表示専用のマテリアルを生成時に一度だけ割り当て、その後は色を書き換えない（PlazaApp の選択色・プレビュー色を上書きしない）。
    /// </summary>
    public class PlazaPrimitiveVisuals : MonoBehaviour
    {
        public const string Version = "primitive-visuals-v1";
        public const string ManagerName = "PlazaPrimitiveVisuals";
        public const string DecorName = "PrimitiveVisual";

        [Tooltip("表示を切り替えるキー（Input System）。None なら無効")]
        public Key toggleKey = Key.F8;
        [Tooltip("新表示の Renderer に影を落とさせる（新表示のときだけ有効。従来表示では Renderer ごと無効）")]
        public bool castShadows = true;

        static PlazaVisualMode mode = PlazaVisualMode.Classic;
        static readonly Dictionary<PrimitiveType, Mesh> meshCache = new Dictionary<PrimitiveType, Mesh>();

        /// <summary>現在の表示モード。</summary>
        public static PlazaVisualMode Mode => mode;
        /// <summary>モードが変わったとき（切替の後）。</summary>
        public static event Action<PlazaVisualMode> ModeChanged;
        /// <summary>直近に有効になった管理コンポーネント（シーンにつき 1 つ）。</summary>
        public static PlazaPrimitiveVisuals Current { get; private set; }

        readonly List<UnityEngine.Object> owned = new List<UnityEngine.Object>();
        readonly Dictionary<string, Material> mats = new Dictionary<string, Material>();
        Shader shader;

        /// <summary>この管理コンポーネントが装飾を作った物体の数（確認用）。</summary>
        public int BuiltCount { get; private set; }

        // ---------------------------------------------------------------- 導入（実行時、シーンを保存し直さない）
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            mode = PlazaVisualMode.Classic;          // Play 開始・起動のたびに従来表示へ
            ModeChanged = null;
            Current = null;
            meshCache.Clear();
            SceneManager.sceneLoaded -= OnSceneLoaded;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            SceneManager.sceneLoaded -= OnSceneLoaded;
            SceneManager.sceneLoaded += OnSceneLoaded;
            for (int i = 0; i < SceneManager.sceneCount; i++) TryInstall(SceneManager.GetSceneAt(i));
        }

        static void OnSceneLoaded(Scene s, LoadSceneMode m) => TryInstall(s);

        /// <summary>PlazaApp を含むシーンにだけ、管理コンポーネントを 1 つ置く（既にあればそれを返す）。</summary>
        public static PlazaPrimitiveVisuals TryInstall(Scene scene)
        {
            if (!scene.IsValid() || !scene.isLoaded) return null;
            bool target = false;
            foreach (var app in FindObjectsByType<PlazaApp>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                if (app.gameObject.scene == scene) { target = true; break; }
            if (!target) return null;
            foreach (var v in FindObjectsByType<PlazaPrimitiveVisuals>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                if (v.gameObject.scene == scene) return v;
            var go = new GameObject(ManagerName);
            SceneManager.MoveGameObjectToScene(go, scene);
            return go.AddComponent<PlazaPrimitiveVisuals>();
        }

        void Awake() { Current = this; }

        void Start()
        {
            BuildAll();
            ApplyAll();
        }

        void Update()
        {
            var kb = Keyboard.current;
            if (kb != null && toggleKey != Key.None && kb[toggleKey].wasPressedThisFrame) Toggle();
        }

        void OnDestroy()
        {
            if (Current == this) Current = null;
            foreach (var o in owned) if (o != null) Destroy(o);      // 生成したマテリアルの所有と破棄
            owned.Clear();
            mats.Clear();
        }

        // ---------------------------------------------------------------- 切替
        public static void SetMode(PlazaVisualMode m)
        {
            mode = m;
            if (Current != null) Current.BuildAll();      // 後から現れた確定物体があれば作る（既にあるものは作らない）
            ApplyAll();
            ModeChanged?.Invoke(m);
        }

        public static void Toggle() => SetMode(mode == PlazaVisualMode.Classic ? PlazaVisualMode.Primitive : PlazaVisualMode.Classic);

        /// <summary>確定物体とプレビューのゴースト（複製された装飾）の両方へ、現在のモードを反映する。</summary>
        public static int ApplyAll()
        {
            int n = 0;
            foreach (var d in FindObjectsByType<PlazaPrimitiveDecor>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                d.Apply(mode);
                n++;
            }
            return n;
        }

        // ---------------------------------------------------------------- 生成
        /// <summary>このシーンの確定物体のうち、装飾が無いものにだけ作る（重複防止。ゴーストは複製済みの装飾を持つので作らない）。</summary>
        public int BuildAll()
        {
            int n = 0;
            foreach (var po in FindObjectsByType<PlazaObject>(FindObjectsSortMode.None))
            {
                if (po.gameObject.scene != gameObject.scene) continue;
                if (po.GetComponentInChildren<PlazaPrimitiveDecor>(true) != null) continue;
                if (Build(po) != null) n++;
            }
            BuiltCount += n;
            return n;
        }

        PlazaPrimitiveDecor Build(PlazaObject po)
        {
            var root = po.transform;
            var legacy = new List<Renderer>(root.GetComponentsInChildren<Renderer>(true));
            if (shader == null)
                foreach (var r in legacy)
                    if (r.sharedMaterial != null && r.sharedMaterial.shader != null) { shader = r.sharedMaterial.shader; break; }
            if (shader == null) shader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");

            var container = new GameObject(DecorName);
            container.transform.SetParent(root, false);
            var s = root.lossyScale;     // 子の単位を m にそろえる（現行のルートは等倍）
            container.transform.localScale = new Vector3(Inv(s.x), Inv(s.y), Inv(s.z));
            var parts = new List<Renderer>();
            var d = po.dimensionsM;
            switch (po.typeId)
            {
                case "bench": BuildBench(container.transform, d, parts); break;
                case "tree": BuildTree(container.transform, d, parts); break;
                case "stall": BuildStall(container.transform, d, parts); break;
                default: Destroy(container); return null;     // 未知の種類は従来表示のまま
            }
            var decor = container.AddComponent<PlazaPrimitiveDecor>();
            decor.Init(po.typeId, legacy.ToArray(), parts.ToArray());
            decor.Apply(mode);
            return decor;
        }

        static float Inv(float v) => Mathf.Abs(v) < 1e-6f ? 1f : 1f / v;

        // 形状（ルートの局所座標、y=0 が接地、正面は local +z）。すべて dimensionsM の外形 [-x/2, x/2]×[0, y]×[-z/2, z/2] の中に収める
        void BuildBench(Transform p, Vector3 d, List<Renderer> parts)
        {
            float W = d.x, H = d.y, D = d.z;
            var wood = Mat("bench_wood", new Color(0.66f, 0.44f, 0.24f), 0.25f);
            var woodDark = Mat("bench_wood_dark", new Color(0.55f, 0.35f, 0.19f), 0.25f);
            var metal = Mat("bench_metal", new Color(0.20f, 0.21f, 0.23f), 0.45f);
            var cube = MeshOf(PrimitiveType.Cube);
            float seatY = 0.45f * H, seatT = 0.07f * H, seatDepth = 0.5f * D, seatZ = 0.1f * D, slatW = 0.96f * W;
            for (int i = 0; i < 3; i++)       // 座面（板 3 枚、前後に隙間）
                parts.Add(Part(p, "SeatSlat" + i, cube, new Vector3(0f, seatY, seatZ + (i - 1) * seatDepth / 3f),
                               new Vector3(slatW, seatT, seatDepth * 0.3f), i == 1 ? woodDark : wood));
            float backZ = -0.36f * D;       // 背もたれは後方（-z）
            parts.Add(Part(p, "BackSlat0", cube, new Vector3(0f, 0.65f * H, backZ), new Vector3(slatW, 0.14f * H, 0.07f * D), wood));
            parts.Add(Part(p, "BackSlat1", cube, new Vector3(0f, 0.83f * H, backZ), new Vector3(slatW, 0.14f * H, 0.07f * D), woodDark));
            float legW = 0.06f * W, legD = 0.08f * D, legX = 0.42f * W;
            float frontLegH = seatY - seatT / 2f, frontLegZ = seatZ + seatDepth / 2f - legD;
            foreach (var sx in new[] { -1f, 1f })
            {
                parts.Add(Part(p, sx < 0 ? "LegFrontL" : "LegFrontR", cube, new Vector3(sx * legX, frontLegH / 2f, frontLegZ),
                               new Vector3(legW, frontLegH, legD), metal));
                parts.Add(Part(p, sx < 0 ? "PostRearL" : "PostRearR", cube, new Vector3(sx * legX, 0.46f * H, backZ),
                               new Vector3(legW, 0.92f * H, legD), metal));
                parts.Add(Part(p, sx < 0 ? "RailL" : "RailR", cube, new Vector3(sx * legX, seatY - seatT, (frontLegZ + backZ) / 2f),
                               new Vector3(legW, 0.04f * H, frontLegZ - backZ), metal));
            }
        }

        void BuildTree(Transform p, Vector3 d, List<Renderer> parts)
        {
            float H = d.y, m = Mathf.Min(d.x, d.z);       // 細身の樹形（幅・奥行きの小さい方に収める）
            var bark = Mat("tree_bark", new Color(0.40f, 0.27f, 0.17f), 0.15f);
            var leaf = Mat("tree_leaf", new Color(0.17f, 0.42f, 0.19f), 0.1f);
            var leafLight = Mat("tree_leaf_light", new Color(0.30f, 0.57f, 0.24f), 0.1f);
            var cyl = MeshOf(PrimitiveType.Cylinder);
            var cap = MeshOf(PrimitiveType.Capsule);
            var sph = MeshOf(PrimitiveType.Sphere);
            parts.Add(Part(p, "RootFlare", cyl, new Vector3(0f, 0.02f * H, 0f), new Vector3(0.32f * m, 0.04f * H, 0.32f * m), bark));
            parts.Add(Part(p, "Trunk", cyl, new Vector3(0f, 0.3f * H, 0f), new Vector3(0.18f * m, 0.6f * H, 0.18f * m), bark));
            parts.Add(Part(p, "Crown", cap, new Vector3(0f, 0.695f * H, 0f), new Vector3(0.9f * m, 0.55f * H, 0.9f * m), leaf));
            parts.Add(Part(p, "CrownAccent0", sph, new Vector3(0.2f * m, 0.6f * H, 0.12f * m), Vector3.one * 0.5f * m, leafLight));
            parts.Add(Part(p, "CrownAccent1", sph, new Vector3(-0.18f * m, 0.74f * H, -0.12f * m), Vector3.one * 0.5f * m, leafLight));
            parts.Add(Part(p, "CrownTop", sph, new Vector3(0f, 0.9f * H, 0f), Vector3.one * 0.45f * m, leafLight));
        }

        void BuildStall(Transform p, Vector3 d, List<Renderer> parts)
        {
            float W = d.x, H = d.y, D = d.z, m = Mathf.Min(W, D);
            var post = Mat("stall_post", new Color(0.33f, 0.24f, 0.17f), 0.2f);
            var counter = Mat("stall_counter", new Color(0.78f, 0.62f, 0.41f), 0.25f);
            var counterTop = Mat("stall_counter_top", new Color(0.90f, 0.82f, 0.64f), 0.3f);
            var wall = Mat("stall_wall", new Color(0.58f, 0.45f, 0.33f), 0.2f);
            var red = Mat("stall_roof_red", new Color(0.80f, 0.20f, 0.17f), 0.2f);
            var cream = Mat("stall_roof_cream", new Color(0.96f, 0.91f, 0.80f), 0.2f);
            var cube = MeshOf(PrimitiveType.Cube);
            var cyl = MeshOf(PrimitiveType.Cylinder);
            var sph = MeshOf(PrimitiveType.Sphere);
            float roofT = 0.05f * H, postH = H - roofT, postDia = 0.05f * m, inset = 0.06f * m;
            foreach (var sx in new[] { -1f, 1f })
                foreach (var sz in new[] { -1f, 1f })
                    parts.Add(Part(p, $"Post{(sx < 0 ? "L" : "R")}{(sz < 0 ? "B" : "F")}", cyl,
                                   new Vector3(sx * (W / 2f - inset), postH / 2f, sz * (D / 2f - inset)),
                                   new Vector3(postDia, postH, postDia), post));
            float counterH = 0.4f * H, counterZ = 0.28f * D;      // カウンターは正面（+z）側
            parts.Add(Part(p, "Counter", cube, new Vector3(0f, counterH / 2f, counterZ), new Vector3(0.9f * W, counterH, 0.3f * D), counter));
            parts.Add(Part(p, "CounterTop", cube, new Vector3(0f, counterH + 0.015f * H, counterZ), new Vector3(0.94f * W, 0.03f * H, 0.34f * D), counterTop));
            parts.Add(Part(p, "BackWall", cube, new Vector3(0f, 0.3f * H, -0.44f * D), new Vector3(0.9f * W, 0.6f * H, 0.04f * D), wall));
            const int bands = 5;               // 縞の屋根（俯瞰でも箱一つと区別できる）と、正面の垂れ幕
            for (int i = 0; i < bands; i++)
            {
                float x = -W / 2f + (i + 0.5f) * W / bands;
                var c = i % 2 == 0 ? red : cream;
                parts.Add(Part(p, "RoofBand" + i, cube, new Vector3(x, H - roofT / 2f, 0f), new Vector3(W / bands, roofT, D), c));
                parts.Add(Part(p, "Valance" + i, cube, new Vector3(x, H - roofT - 0.05f * H, D / 2f - 0.015f * D),
                               new Vector3(W / bands, 0.1f * H, 0.03f * D), c));
            }
            var goods = new[] { new Color(0.95f, 0.55f, 0.12f), new Color(0.95f, 0.85f, 0.20f), new Color(0.45f, 0.70f, 0.25f) };
            for (int i = 0; i < goods.Length; i++)      // カウンターの上の品物
                parts.Add(Part(p, "Goods" + i, sph, new Vector3((i - 1) * 0.25f * W, counterH + 0.03f * H + 0.06f * m, counterZ),
                               Vector3.one * 0.12f * m, Mat("stall_goods" + i, goods[i], 0.35f)));
        }

        /// <summary>部品を 1 つ作る。center・size は m（ルートの局所座標）。メッシュの実際の外形で割って大きさを合わせる（組み込みメッシュの基準寸法に依存しない）。</summary>
        Renderer Part(Transform parent, string name, Mesh mesh, Vector3 center, Vector3 size, Material mat)
        {
            var go = new GameObject(name, typeof(MeshFilter), typeof(MeshRenderer));   // Collider を作らない
            go.transform.SetParent(parent, false);
            var b = mesh.bounds;
            var sc = new Vector3(size.x / Mathf.Max(b.size.x, 1e-6f), size.y / Mathf.Max(b.size.y, 1e-6f), size.z / Mathf.Max(b.size.z, 1e-6f));
            go.transform.localPosition = center - Vector3.Scale(b.center, sc);
            go.transform.localRotation = Quaternion.identity;
            go.transform.localScale = sc;
            go.GetComponent<MeshFilter>().sharedMesh = mesh;
            var r = go.GetComponent<MeshRenderer>();
            r.sharedMaterial = mat;
            r.shadowCastingMode = castShadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
            r.receiveShadows = true;
            r.enabled = false;                 // 表示は Apply で決める
            return r;
        }

        Material Mat(string key, Color c, float smoothness)
        {
            if (mats.TryGetValue(key, out var m) && m != null) return m;
            m = new Material(shader) { name = "PlazaPrimitive_" + key, color = c, hideFlags = HideFlags.DontSave };
            if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", c);
            if (m.HasProperty("_Smoothness")) m.SetFloat("_Smoothness", smoothness);
            if (m.HasProperty("_Glossiness")) m.SetFloat("_Glossiness", smoothness);
            mats[key] = m;
            owned.Add(m);
            return m;
        }

        /// <summary>標準プリミティブのメッシュ（組み込みのメッシュを使い、Collider を生成しない）。</summary>
        public static Mesh MeshOf(PrimitiveType t)
        {
            if (meshCache.TryGetValue(t, out var m) && m != null) return m;
            string file = t == PrimitiveType.Cube ? "Cube.fbx" : t == PrimitiveType.Cylinder ? "Cylinder.fbx"
                : t == PrimitiveType.Sphere ? "Sphere.fbx" : t == PrimitiveType.Capsule ? "Capsule.fbx" : null;
            m = file != null ? Resources.GetBuiltinResource<Mesh>(file) : null;
            if (m == null)
            {
                // 予備: 一時的なプリミティブからメッシュだけを取り、同じ呼び出しの中で Collider ごと即時に破棄する（物理の更新を挟まない）
                var tmp = GameObject.CreatePrimitive(t);
                DestroyImmediate(tmp.GetComponent<Collider>());
                m = tmp.GetComponent<MeshFilter>().sharedMesh;
                DestroyImmediate(tmp);
            }
            meshCache[t] = m;
            return m;
        }
    }
}
