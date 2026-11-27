import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  BookOpen,
  Briefcase,
  Code2,
  FlaskConical,
  Lightbulb,
  PenTool,
  ArrowRight,
} from "lucide-react";
import { Badge } from "../ui/Badge";

const CATEGORIES = [
  "All",
  "Productivity",
  "Research",
  "Learning",
  "Writing",
  "Programming",
  "Creativity",
] as const;

const CAPABILITY_TEMPLATES = [
  {
    category: "Productivity",
    title: "Decision Brief & Action Plan",
    description: "Turn messy meeting notes or goals into structured priorities, owners, and next steps.",
    icon: Briefcase,
    prompt: "Help me structure an actionable decision brief with risks, milestones, and owners for: ",
  },
  {
    category: "Research",
    title: "Comparative Technical Analysis",
    description: "Evaluate competing architectures, databases, or libraries with explicit trade-offs.",
    icon: FlaskConical,
    prompt: "Compare the trade-offs, failure modes, and ideal use cases for: ",
  },
  {
    category: "Learning",
    title: "First-Principles Concept Tutor",
    description: "Break down complex concepts step by step with intuition and quick self-check questions.",
    icon: BookOpen,
    prompt: "Explain the following topic from first principles with a concrete analogy and 3 check questions: ",
  },
  {
    category: "Writing",
    title: "Clear Executive & Technical Editing",
    description: "Tighten drafts for clarity, precision, and tone without losing original meaning.",
    icon: PenTool,
    prompt: "Edit the following draft for clarity, conciseness, and crisp structure while preserving my voice:\n\n",
  },
  {
    category: "Programming",
    title: "Code Review & Refactoring Partner",
    description: "Identify edge cases, race conditions, and modular improvements across Python and TypeScript.",
    icon: Code2,
    prompt: "Review this code for correctness, edge cases, and maintainability improvements:\n\n",
  },
  {
    category: "Creativity",
    title: "Structured Brainstorming Matrix",
    description: "Generate distinct product angles, naming directions, and non-obvious concepts.",
    icon: Lightbulb,
    prompt: "Brainstorm 6 distinct, grounded directions across different constraints for: ",
  },
];

export function ExploreView() {
  const [selectedCategory, setSelectedCategory] = useState<string>("All");
  const navigate = useNavigate();

  const items =
    selectedCategory === "All"
      ? CAPABILITY_TEMPLATES
      : CAPABILITY_TEMPLATES.filter((c) => c.category === selectedCategory);

  return (
    <div className="h-full overflow-y-auto p-6 sm:p-8">
      <div className="mx-auto max-w-5xl">
        <div className="border-b border-[var(--border-subtle)] pb-5">
          <h1 className="text-2xl font-semibold tracking-tight">Explore ATOMIC AI</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Discover built-in workflows and start a conversation across verified zero-cost models.
          </p>
        </div>

        <div className="mt-5 flex flex-wrap gap-1.5">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                selectedCategory === cat
                  ? "bg-[var(--accent-soft)] text-[var(--accent-text)]"
                  : "border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.title}
                className="flex flex-col justify-between rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[var(--bg-secondary)] text-[var(--accent)]">
                      <Icon className="h-4 w-4" />
                    </div>
                    <Badge variant="neutral">{item.category}</Badge>
                  </div>
                  <h2 className="mt-3.5 text-sm font-semibold text-[var(--text-primary)]">
                    {item.title}
                  </h2>
                  <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                    {item.description}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => navigate("/", { state: { starterPrompt: item.prompt } })}
                  className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-[var(--accent)] hover:underline cursor-pointer"
                >
                  <span>Use in New Chat</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
