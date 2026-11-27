import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ChatWorkspace } from "../components/chat/ChatWorkspace";
import { Composer } from "../components/chat/Composer";

describe("Composer and ChatWorkspace", () => {
  it("submits prompt on click and shows stop button during streaming", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const onSend = vi.fn();
    const onStop = vi.fn();

    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <Composer
          isStreaming={false}
          onSend={onSend}
          onStop={onStop}
          selectedModel={{ provider_id: "auto", model_id: "auto" }}
          onModelChange={vi.fn()}
        />
      </QueryClientProvider>
    );

    const user = userEvent.setup();
    expect(screen.queryByRole("button", { name: /generation tools/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Max$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Ultra Max/i })).toBeInTheDocument();

    const input = screen.getByPlaceholderText(/message atomic ai/i);
    await user.type(input, "Hello world");
    await user.click(screen.getByRole("button", { name: /send message/i }));
    expect(onSend).toHaveBeenCalledWith("Hello world", []);

    rerender(
      <QueryClientProvider client={qc}>
        <Composer
          isStreaming={true}
          onSend={onSend}
          onStop={onStop}
          selectedModel={{ provider_id: "auto", model_id: "auto" }}
          onModelChange={vi.fn()}
        />
      </QueryClientProvider>
    );

    const stopBtn = screen.getByRole("button", { name: /stop generation/i });
    await user.click(stopBtn);
    expect(onStop).toHaveBeenCalled();
  });

  it("renders empty welcome state without asking ordinary users for API keys", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ChatWorkspace />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByText("What can I help you with?")).toBeInTheDocument();
    expect(screen.queryByText(/enter your api key/i)).not.toBeInTheDocument();
  });
});
