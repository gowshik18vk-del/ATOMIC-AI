import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ModelSelector } from "../components/chat/ModelSelector";
import * as api from "../lib/api-client";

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
});
