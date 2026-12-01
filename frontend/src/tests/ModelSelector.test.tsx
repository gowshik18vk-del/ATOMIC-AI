import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const memoryStorage = vi.hoisted(() => {
  let store: Record<string, string> = {};
  const storage = {
    getItem: (k: string) => (k in store ? store[k] : null),
    setItem: (k: string, v: string) => {
      store[k] = String(v);
    },
    removeItem: (k: string) => {
      delete store[k];
    },
    clear: () => {
      store = {};
    },
  };
  Object.defineProperty(globalThis, "localStorage", {
    value: storage,
    configurable: true,
  });
  return storage;
});

import { ModelSelector } from "../components/chat/ModelSelector";
import * as api from "../lib/api-client";
import { useAppStore } from "../store/useAppStore";

beforeEach(() => {
  memoryStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useAppStore.setState({ authModalOpen: false });
});

describe("ModelSelector", () => {
  it("displays verified free models grouped by provider and filters on search", async () => {
    vi.spyOn(api.apiClient, "getModels").mockResolvedValue({
      models: [
        {
          model_id: "gemini-3.8-flash",
          model_name: "Gemini 3.8 Flash",
          provider_id: "gemini",
          provider_name: "Google Gemini",
          description: "Fast multimodal model",
          context_length: 1048576,
          input_price: 0,
          output_price: 0,
          currency: "USD",
          capabilities: {
            text_generation: true,
            image_input: true,
            tool_calling: true,
            structured_json: true,
            streaming: true,
            reasoning: true,
          },
          streaming_supported: true,
          free_tier_eligible: true,
          eligibility_status: "VERIFIED_FREE",
          eligibility_reason: "Free tier",
          availability_status: "available",
          supported_parameters: [],
          credit_cost: 60,
          credit_multiplier: 1,
          recommended_task: null,
          last_verified_at: new Date().toISOString(),
        },
        {
          model_id: "llama-3.3-70b-versatile",
          model_name: "Llama 3.3 70B Versatile",
          provider_id: "groq",
          provider_name: "Groq",
          description: "Fast LPU inference",
          context_length: 131072,
          input_price: 0,
          output_price: 0,
          currency: "USD",
          capabilities: {
            text_generation: true,
            image_input: false,
            tool_calling: true,
            structured_json: true,
            streaming: true,
            reasoning: false,
          },
          streaming_supported: true,
          free_tier_eligible: true,
          eligibility_status: "VERIFIED_FREE",
          eligibility_reason: "Free tier",
          availability_status: "available",
          supported_parameters: [],
          credit_cost: 120,
          credit_multiplier: 2,
          recommended_task: "coding",
          last_verified_at: new Date().toISOString(),
        },
      ],
      providers: [
        { provider_id: "gemini", provider_name: "Google Gemini", available: true, free_models_count: 1 },
        { provider_id: "groq", provider_name: "Groq", available: true, free_models_count: 1 },
      ],
      total_free_models: 2,
      last_refreshed_at: new Date().toISOString(),
      auto_available: true,
    });

    vi.spyOn(api.apiClient, "getPreferences").mockResolvedValue({
      id: "default",
      theme: "system",
      default_model: "auto",
      default_provider: "auto",
      sidebar_state: "expanded",
      language: "en",
      custom_instructions: "",
      response_length: "balanced",
      response_tone: "professional",
      recently_used_models: [],
      composer_preferences: {},
      updated_at: new Date().toISOString(),
    });

    vi.spyOn(api.apiClient, "getMe").mockResolvedValue({
      user_id: "user-1",
      name: "Signed In User",
      email: "user@example.com",
      avatar_url: null,
      auth_provider: "google",
      is_owner: false,
      is_unlimited: false,
      daily_credit_limit: 5000,
      credits_used_today: 0,
      credits_remaining_today: 5000,
      referral_code: "ATOMIC-USR",
      referred_by_code: null,
      firebase_enabled: true,
      firebase_project_id: "atomic-ai-fafdc",
    });

    const onChange = vi.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ModelSelector value={{ provider_id: "auto", model_id: "auto" }} onChange={onChange} />
      </QueryClientProvider>
    );

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /select ai model/i }));

    await waitFor(() => {
      expect(screen.getByText("Gemini 3.8 Flash")).toBeInTheDocument();
      expect(screen.getByText("Llama 3.3 70B Versatile")).toBeInTheDocument();
    });
    expect(screen.queryByText("Google Gemini")).not.toBeInTheDocument();

    await user.type(screen.getByPlaceholderText(/search free models/i), "Llama");
    expect(screen.queryByText("Gemini 3.8 Flash")).not.toBeInTheDocument();
    expect(screen.getByText("Llama 3.3 70B Versatile")).toBeInTheDocument();

    await user.click(screen.getByText("Llama 3.3 70B Versatile"));
    expect(onChange).toHaveBeenCalledWith({
      provider_id: "groq",
      model_id: "llama-3.3-70b-versatile",
    });
  });

  it("groups models into non-repeating categories and allows selecting all models without login", async () => {
    vi.spyOn(api.apiClient, "getModels").mockResolvedValue({
      models: [
        {
          model_id: "gemini-3-flash-preview",
          model_name: "Atomic AI",
          provider_id: "gemini",
          provider_name: "Google Gemini",
          description: "Flagship",
          context_length: 1048576,
          input_price: 0,
          output_price: 0,
          currency: "USD",
          capabilities: {
            text_generation: true,
            image_input: true,
            tool_calling: true,
            structured_json: true,
            streaming: true,
            reasoning: true,
          },
          streaming_supported: true,
          free_tier_eligible: true,
          eligibility_status: "VERIFIED_FREE",
          eligibility_reason: "Free tier",
          availability_status: "available",
          supported_parameters: [],
          credit_cost: 0,
          credit_multiplier: 0,
          recommended_task: "flagship",
          last_verified_at: new Date().toISOString(),
        },
        {
          model_id: "mistralai/mistral-large-4-1t-a52b",
          model_name: "Mistral Large 4 1T A52B",
          provider_id: "nvidia",
          provider_name: "NVIDIA NIM",
          description: "Coding",
          context_length: 128000,
          input_price: 0,
          output_price: 0,
          currency: "USD",
          capabilities: {
            text_generation: true,
            image_input: false,
            tool_calling: true,
            structured_json: false,
            streaming: true,
            reasoning: false,
          },
          streaming_supported: true,
          free_tier_eligible: true,
          eligibility_status: "VERIFIED_FREE",
          eligibility_reason: "Free tier",
          availability_status: "available",
          supported_parameters: [],
          credit_cost: 120,
          credit_multiplier: 2,
          recommended_task: "coding",
          last_verified_at: new Date().toISOString(),
        },
      ],
      providers: [],
      total_free_models: 2,
      last_refreshed_at: new Date().toISOString(),
      auto_available: true,
    });

    vi.spyOn(api.apiClient, "getPreferences").mockResolvedValue({
      id: "default",
      theme: "system",
      default_model: "auto",
      default_provider: "auto",
      sidebar_state: "expanded",
      language: "en",
      custom_instructions: "",
      response_length: "balanced",
      response_tone: "professional",
      recently_used_models: ["gemini::gemini-3-flash-preview", "nvidia::mistralai/mistral-large-4-1t-a52b"],
      composer_preferences: {},
      updated_at: new Date().toISOString(),
    });

    vi.spyOn(api.apiClient, "getMe").mockResolvedValue({
      user_id: "guest-1",
      name: "Guest User",
      email: null,
      avatar_url: null,
      auth_provider: "guest",
      is_owner: false,
      is_unlimited: false,
      daily_credit_limit: 5000,
      credits_used_today: 0,
      credits_remaining_today: 5000,
      referral_code: "ATOMIC-ABC",
      referred_by_code: null,
      firebase_enabled: true,
      firebase_project_id: "atomic-ai-fafdc",
    });

    const onChange = vi.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ModelSelector value={{ provider_id: "auto", model_id: "auto" }} onChange={onChange} />
      </QueryClientProvider>
    );

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /select ai model/i }));

    await waitFor(() => {
      expect(screen.getByText("Flagship")).toBeInTheDocument();
      expect(screen.getByText("Coding & Reasoning")).toBeInTheDocument();
    });

    // No model repeated twice even when present in recently_used_models
    expect(screen.getAllByText("Atomic AI")).toHaveLength(1);
    expect(screen.getAllByText("Mistral Large 4 1T A52B")).toHaveLength(1);

    // Guest can select Atomic AI
    await user.click(screen.getByText("Atomic AI"));
    expect(onChange).toHaveBeenCalledWith({
      provider_id: "gemini",
      model_id: "gemini-3-flash-preview",
    });

    // Re-open and click any other model -> selects it directly without opening AuthModal
    await user.click(screen.getByRole("button", { name: /select ai model/i }));
    await user.click(screen.getByText("Mistral Large 4 1T A52B"));
    expect(onChange).toHaveBeenCalledTimes(2);
    expect(onChange).toHaveBeenLastCalledWith({
      provider_id: "nvidia",
      model_id: "mistralai/mistral-large-4-1t-a52b",
    });
    expect(useAppStore.getState().authModalOpen).toBe(false);
  });
});
