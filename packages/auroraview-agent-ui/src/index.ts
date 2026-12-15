export { AgentAvatar, avatarPresets, validAvatar } from "./avatar.js";
export {
  AGENT_APPROVAL_LIMITS,
  AGENT_APPROVAL_SCHEMA,
  readAgentApproval,
  type AgentApproval,
  type AgentApprovalDecision,
  type AgentApprovalStatus,
} from "./approval-model.js";
export { AgentApprovalCard, type AgentApprovalCardProps, type AgentApprovalLabels } from "./approval.js";
export {
  AGENT_ACTIVITY_LIMITS,
  AGENT_ACTIVITY_SCHEMA,
  mergeAgentActivities,
  parseAgentActivityFences,
  readAgentActivities,
  type AgentActivity,
  type AgentActivityFenceResult,
  type AgentActivityStatus,
  type AgentCommandActivity,
  type AgentDiffActivity,
  type AgentToolActivity,
} from "./activity-model.js";
export {
  AgentActivityList,
  AgentCommandCard,
  AgentDiffPreview,
  AgentToolCard,
  parseUnifiedDiff,
  type AgentActivityLabels,
  type AgentActivityListProps,
  type AgentCommandCardProps,
  type AgentDiffPreviewProps,
  type AgentToolCardProps,
} from "./activity.js";
export { AgentActivityTrace, type AgentActivityTraceProps } from "./activity-trace.js";
export {
  AgentMarkdown,
  type AgentMarkdownLabels,
  type AgentMarkdownLink,
  type AgentMarkdownMedia,
  type AgentMarkdownProps,
} from "./agent-markdown.js";
export {
  AgentAttachmentCard,
  AgentAttachmentList,
  type AgentAttachment,
  type AgentAttachmentCardProps,
  type AgentAttachmentListProps,
} from "./attachment.js";
export {
  AgentBrowser,
  AgentBrowserFrame,
  type AgentBrowserFrameProps,
  type AgentBrowserLabels,
  type AgentBrowserProps,
} from "./browser.js";
export {
  resolveAgentBrowserAddress,
  type AgentBrowserNavigation,
  type AgentBrowserTab,
} from "./browser-model.js";
export {
  AgentBrowserNativeSurface,
  type AgentBrowserNativeSurfaceProps,
  type AgentBrowserSurfaceState,
} from "./browser-surface.js";
export {
  AgentThread,
  type AgentChatDecoration,
  type AgentChatSkin,
  type AgentMessage,
  type AgentPendingTurn,
  type AgentThreadProps,
} from "./thread.js";
export {
  AgentWorkspace,
  type AgentWorkspaceLayout,
  type AgentWorkspacePanel,
  type AgentWorkspacePreset,
  type AgentWorkspaceProps,
} from "./workspace.js";
export type { AgentComposerSkills, AgentComposerTargets, AgentTarget } from "./composer-targets.js";
export {
  AGENT_HOST_CONTRACT_SCHEMA,
  resolveAgentHostSurface,
  type AgentHostMemoryFile,
  type AgentHostSurface,
  type AgentHostSurfaceKind,
  type AgentMemoryBridge,
} from "./host-contract.js";
export {
  AgentPresenceStatus,
  resolveAgentPresencePhase,
  type AgentPresenceLabels,
  type AgentPresencePhase,
  type AgentPresenceResolutionInput,
  type AgentPresenceStatusProps,
} from "./presence.js";
export {
  AgentChangedFilesCard,
  AgentChoiceCard,
  AgentParameterForm,
  AgentResourceCard,
  type AgentChangedFile,
  type AgentChangedFilesCardProps,
  type AgentChangedFilesLabels,
  type AgentChoiceCardProps,
  type AgentChoiceOption,
  type AgentParameterField,
  type AgentParameterFormLabels,
  type AgentParameterFormProps,
  type AgentParameterSelectOption,
  type AgentParameterValue,
  type AgentResourceCardProps,
  type AgentResourceItem,
} from "./interactive-cards.js";
export {
  AgentDocumentPatchCard,
  AgentNumberScrubber,
  AgentSceneOutliner,
  AgentSlideOutlineCard,
  AgentVectorInput,
  type AgentDocumentPatchCardProps,
  type AgentNumberScrubberProps,
  type AgentSceneNode,
  type AgentSceneOutlinerProps,
  type AgentSlideOutlineCardProps,
  type AgentSlideOutlineItem,
  type AgentVectorInputProps,
} from "./dcc-office-primitives.js";

export {
  AgentComposerFooter, AgentVoiceButton, AgentProjectPicker,
  type AgentVoiceState, type AgentVoiceButtonProps, type AgentProjectPickerProps,
} from "./composer-controls.js";
