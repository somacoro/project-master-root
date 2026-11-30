using System;

// JsonUtility用のDTO。Python側の SceneState のうち Unity が必要とする項目だけを持つ。
// boundary / footprint_local_xz 等の入れ子配列は宣言せず、受信時は無視される（送信時はPythonがカタログで補完）。
namespace Plaza
{
    [Serializable] public class Vec3Dto { public float x, y, z; }

    [Serializable]
    public class ObjectDto
    {
        public string object_id;
        public string type_id;
        public Vec3Dto position_m;
        public float yaw_deg;
        public Vec3Dto dimensions_m;
    }

    [Serializable]
    public class SceneDto
    {
        public string session_id;
        public int scene_revision;
        public string catalog_version;
        public ObjectDto[] objects;
    }

    [Serializable] public class ErrorDto { public string code; public string message; }

    /// <summary>状態を変える操作への応答。status が無ければ「決定的な答えが得られていない」とみなす。</summary>
    public interface IServerReply { string Status { get; } ErrorDto Error { get; } }

    [Serializable] public class TaskPositionDto { public string object_id; public float x; public float z; }

    [Serializable]
    public class PilotTaskResponse
    {
        public string status;
        public string task_id;
        public string title;
        public string version;
        public string[] card_lines;
        public string[] phrase_examples;
        public TaskPositionDto[] positions;
        public ErrorDto error;
    }

    [Serializable]
    public class SessionMetaDto
    {
        public string participant_id;
        public string task_id;
        public string condition_code;
        public string ui_mode;   // participant / researcher
    }

    [Serializable]
    public class CreateSessionRequest
    {
        public SceneDto scene;
        public string learner_id;
        public string selection_condition;   // no_preference / history_llm / explicit_state
        public SessionMetaDto meta;
    }

    // ---- 研究者パネル用（Python の research_view）。辞書は使わず配列のみ
    [Serializable]
    public class FeatureRowDto
    {
        public string feature_id;
        public string name;
        public float committed;
        public bool has_proposal;
        public float proposal;
    }

    [Serializable] public class WeightRowDto { public string feature_id; public string name; public float value; }

    [Serializable]
    public class LearnerRowDto
    {
        public string learner_id;
        public bool active;
        public int update_count;
        public WeightRowDto[] weights;
    }

    [Serializable]
    public class EvidenceRowDto
    {
        public string evidence_id;
        public string feature_id;
        public int polarity;
        public string scope;
        public string status;
        public string episode_id;
        public string source_span;
        public bool supported;
    }

    [Serializable]
    public class ResearchViewDto
    {
        public string active_learner_id;
        public string selection_condition;
        public string feature_set_version;
        public string interpreter_id;
        public string config_version;
        public string episode_id;
        public FeatureRowDto[] features;
        public LearnerRowDto[] learners;
        public WeightRowDto[] active_weights;   // 候補選択に使う重み（使用中の方式のみ）
        public EvidenceRowDto[] evidence;
        public string[] audit_lines;
        public string task_id;                  // 配置課題（scope_v3）
        public string[] task_policies;          // 有効な課題方針
        public WeightRowDto[] general_weights;  // 使用中の方式の一般的好み
        public WeightRowDto[] task_weights;     // 使用中の方式の課題方針
        public string[] task_evaluations;       // この課題で成立した「今回の配置への評価」（scope_v4）
        public WeightRowDto[] evaluation_weights;
        public string[] distance_lines;         // distance_evidence_v1: 距離の証拠・推定（研究者表示）
        public string distance_question_id;     // 保留中の範囲の確認（空なら無し）
        public string distance_question_text;

        public static float ValueOf(WeightRowDto[] rows, string featureId)
        {
            if (rows != null) foreach (var w in rows) if (w.feature_id == featureId) return w.value;
            return 0f;
        }

        public float Weight(string learnerId, string featureId)
        {
            if (learners == null) return 0f;
            foreach (var l in learners)
                if (l.learner_id == learnerId)
                    foreach (var w in l.weights) if (w.feature_id == featureId) return w.value;
            return 0f;
        }
    }

    [Serializable]
    public class CreateSessionResponse
    {
        public string status;
        public string session_id;
        public SceneDto scene;
        public ErrorDto error;
        public ResearchViewDto research;
    }

    [Serializable]
    public class ProposeRequest
    {
        public string request_id;
        public int base_scene_revision;
        public string utterance;
        public string[] selected_ids;
    }

    /// <summary>提示中の案への距離の評価（distance_evidence_v1）。距離の値は送らない（サーバが提示した配置から計算）。</summary>
    [Serializable]
    public class ScopeDto { public string kind; }    // 空 = 範囲未確定

    [Serializable]
    public class DistanceFeedbackDto
    {
        public string kind;           // too_close / too_far / acceptable
        public string proposal_id;    // 評価した提示案
        public string source_span;
        public ScopeDto scope;
    }

    [Serializable]
    public class DistanceFeedbackRequest
    {
        public string request_id;
        public int base_scene_revision;
        public string utterance;
        public string[] selected_ids;
        public string[] structured_evidence = new string[0];   // 解釈器を通さない（ボタン入力）
        public DistanceFeedbackDto distance_feedback;
    }

    [Serializable]
    public class ScopeAnswerDto { public string question_id; public string answer; }   // this_object / task / general / cancel

    [Serializable]
    public class ScopeAnswerRequest
    {
        public string request_id;
        public int base_scene_revision;
        public string utterance;
        public string[] selected_ids;
        public string[] structured_evidence = new string[0];
        public ScopeAnswerDto scope_answer;
    }

    [Serializable]
    public class MoveIntentDto
    {
        public string action = "move";
        public string[] resolved_target_ids;
        public Vec3Dto delta_m;
    }

    /// <summary>モックの構造化移動指示（発話解釈を経由しない）。</summary>
    [Serializable]
    public class ProposeStructuredRequest
    {
        public string request_id;
        public int base_scene_revision;
        public string[] selected_ids;
        public MoveIntentDto intent;
    }

    [Serializable]
    public class ProposalDto
    {
        public string proposal_id;
        public int base_scene_revision;
        public string status;
        public string[] changed_object_ids;
        public SceneDto scene;
        public string description;
        public string description_neutral;
        public string selection_condition;
        public string candidate_set_id;
    }

    [Serializable]
    public class ProposeResponse : IServerReply
    {
        public string status;   // proposed / knowledge_recorded / clarification_required / failed
        public string request_id;
        public string message;
        public ProposalDto proposal;
        public ErrorDto error;
        public string[] interpretation_notes;
        public ResearchViewDto research;
        public string Status => status;
        public ErrorDto Error => error;
    }

    [Serializable]
    public class FeedbackRequest
    {
        public string request_id;
        public string proposal_id;
        public string decision;  // accept / reject
    }

    [Serializable]
    public class FeedbackResponse : IServerReply
    {
        public string status;
        public string decision;
        public string proposal_id;
        public SceneDto scene;
        public int scene_revision;
        public bool duplicate;
        public ErrorDto error;
        public ResearchViewDto research;
        public string Status => status;
        public ErrorDto Error => error;
    }

    [Serializable]
    public class TaskResetRequest
    {
        public string request_id;
        public string reason = "task_end_by_user";
    }

    [Serializable]
    public class TaskResetResponse : IServerReply
    {
        public string status;
        public string ended_task_id;
        public string task_id;
        public ErrorDto error;
        public ResearchViewDto research;
        public string Status => status;
        public ErrorDto Error => error;
    }

    [Serializable]
    public class AbortRequest
    {
        public string request_id;
        public string reason = "technical_failure";
        public string detail;
    }

    [Serializable] public class AbortResponse { public string status; public bool aborted; }

    [Serializable]
    public class StateResponse
    {
        public string status;
        public string session_id;
        public SceneDto scene;
        public string[] pending_proposal_ids;
        public bool aborted;
        public ErrorDto error;
        public ResearchViewDto research;
    }
}
