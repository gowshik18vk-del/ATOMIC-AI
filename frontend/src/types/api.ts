export type FreeEligibilityStatus = "VERIFIED_FREE" | "PAID" | "UNKNOWN";

export type AvailabilityStatus = "available" | "unavailable" | "rate_limited" | "degraded";

export interface ModelCapabilities {
  text_generation: boolean;
  image_input: boolean;
  image_generation?: boolean;
  video_generation?: boolean;
  tool_calling: boolean;
  structured_json: boolean;
  streaming: boolean;
  reasoning: boolean;
}

export type ReasoningMode = "standard" | "max" | "ultra_max";

export interface AuthStatus {
  user_id: string;
  name: string;
  email: string | null;
  avatar_url: string | null;
  auth_provider: string;
  is_owner: boolean;
  is_unlimited: boolean;
  daily_credit_limit: number;
  credits_used_today: number;
  credits_remaining_today: number | null;
  referral_code: string;
  referred_by_code: string | null;
  firebase_enabled: boolean;
  firebase_project_id: string | null;
}

export interface AuthSessionResponse {
  token: string;
  user: AuthStatus;
}

export interface NormalizedModel {
  model_id: string;
  model_name: string;
  provider_id: string;
  provider_name: string;
  description: string;
  context_length: number | null;
  input_price: number | null;
  output_price: number | null;
  currency: string;
  capabilities: ModelCapabilities;
  streaming_supported: boolean;
  free_tier_eligible: boolean;
  eligibility_status: FreeEligibilityStatus;
  eligibility_reason: string;
  availability_status: AvailabilityStatus;
  supported_parameters: string[];
  credit_cost: number;
  credit_multiplier: number;
  recommended_task: string | null;
  last_verified_at: string;
}

export interface PublicProviderSummary {
  provider_id: string;
  provider_name: string;
  available: boolean;
  free_models_count: number;
}

export interface ModelsCatalogueResponse {
  models: NormalizedModel[];
  providers: PublicProviderSummary[];
  total_free_models: number;
  last_refreshed_at: string | null;
  auto_available: boolean;
}

export interface OwnerProviderStatus {
  provider_id: string;
  provider_name: string;
  credential_configured: boolean;
  connection_status: string;
  discovered_models_count: number;
  verified_free_models_count: number;
  last_health_check: string | null;
  last_catalogue_refresh: string | null;
  last_error: string | null;
  data_policy_note: string;
}

export interface OwnerProvidersResponse {
  providers: OwnerProviderStatus[];
  quotas: Record<string, number>;
}

export interface AttachmentItem {
  name: string;
  mime_type: string;
  content_text?: string;
  data_url?: string;
}

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface ArtifactFile {
  path: string;
  content: string;
  language: string;
}

export interface ArtifactItem {
  id: string;
  conversation_id: string;
  message_id: string;
  title: string;
  description: string;
  project_type: "website" | "game" | "application" | "image" | "video";
  runtime_type: string;
  entry_file: string;
  files: ArtifactFile[];
  revision: number;
  parent_artifact_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  model_id: string | null;
  provider_id: string | null;
  attachments: AttachmentItem[] | null;
  token_usage: TokenUsage | null;
  error_message: string | null;
  artifact?: ArtifactItem | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  model_id: string;
  provider_id: string;
  project_id: string | null;
  is_archived: boolean;
  is_starred: boolean;
  created_at: string;
  updated_at: string;
  message_count: number;
  last_message_preview: string | null;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[];
}

export interface ConversationSearchHit {
  conversation: Conversation;
  matched_snippet: string | null;
}

export interface ProjectFile {
  id: string;
  project_id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  content_text: string;
  created_at: string;
}

export interface Project {
  id: string;
  name: string;
  description: string;
  instructions: string;
  created_at: string;
  updated_at: string;
  conversation_count: number;
  file_count: number;
  files: ProjectFile[];
}

export interface UserPreferences {
  id: string;
  theme: "light" | "dark" | "system";
  default_model: string;
  default_provider: string;
  sidebar_state: "expanded" | "collapsed";
  language: string;
  custom_instructions: string;
  response_length: "concise" | "balanced" | "detailed";
  response_tone: "professional" | "neutral" | "friendly" | "technical";
  recently_used_models: string[];
  composer_preferences: Record<string, unknown>;
  updated_at: string;
}

export interface PluginItem {
  id: string;
  name: string;
  description: string;
  icon: string;
  category: string;
  connection_status: "active" | "disconnected" | "coming_soon";
  enabled: boolean;
  permissions: string[];
  config: Record<string, unknown>;
  updated_at: string;
}

export interface NormalizedApiError {
  code: string;
  message: string;
  retryable: boolean;
  provider_id?: string;
}
