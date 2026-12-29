import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import ReportItemsPanel from "../ReportItemsPanel";
import UserFactForm from "../UserFactForm";

describe("SkillsAuditAndConciseness", () => {
  it("ReportItemsPanel shows unbacked skills audit and triggers 1-click removal", async () => {
    const user = userEvent.setup();
    const onDeleteSkillFact = vi.fn();
    const onRejectSkillChange = vi.fn();

    render(
      <ReportItemsPanel
        items={[]}
        disabled={false}
        onShowChanges={vi.fn()}
        onOpenLocation={vi.fn()}
        onOpenFacts={vi.fn()}
        unbackedSkills={[
          {
            item_id: "d1",
            text: "GitLab",
            user_fact_id: "u1",
            change_id: "c_u1",
          },
          {
            item_id: "d2",
            text: "Elasticsearch",
            user_fact_id: null,
            change_id: "c_imp_1",
          },
          {
            item_id: "d3",
            text: "Prometheus",
            user_fact_id: null,
            change_id: null,
          },
        ]}
        onRejectSkillChange={onRejectSkillChange}
        onDeleteSkillFact={onDeleteSkillFact}
      />,
    );

    const audit = screen.getByTestId("unbacked-skills-audit");
    expect(audit).toHaveTextContent(
      "Skills listed without experience evidence (3)",
    );
    expect(audit).toHaveTextContent("GitLab");
    expect(audit).toHaveTextContent("Elasticsearch");
    expect(audit).toHaveTextContent("Prometheus");

    await user.click(screen.getByRole("button", { name: "Remove GitLab" }));
    expect(onDeleteSkillFact).toHaveBeenCalledWith("u1");

    await user.click(
      screen.getByRole("button", { name: "Remove Elasticsearch" }),
    );
    expect(onRejectSkillChange).toHaveBeenCalledWith("c_imp_1");

    expect(
      screen.queryByRole("button", { name: "Remove Prometheus" }),
    ).not.toBeInTheDocument();
  });

  it("UserFactForm warns when the selected experience already has >= 2 added bullets", async () => {
    const user = userEvent.setup();
    const queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <UserFactForm
            rid="r1"
            gap={{
              canonical: "stakeholder management",
              display: "Stakeholder Management",
              category: "soft",
              required: false,
              fact_eligible: true,
              allowed_targets: ["bullet"],
              importance: 0.8,
              suggestion: "Add an example",
              related_to: [],
            }}
            entries={[{ id: "e1", label: "Senior Engineer — Appgate" }]}
            limit={{ current: 10, default: 10, hard_max: 50 }}
            count={2}
            onClose={vi.fn()}
            existingFacts={[
              {
                id: "f1",
                canonical: "leadership",
                display: "Leadership",
                target: "bullet",
                entry_ids: ["e1"],
                statement: "Led cross-functional platform migration.",
                attested: true,
                has_number: false,
                needs_entry: false,
                created_at: "2026-01-01T00:00:00Z",
              },
              {
                id: "f2",
                canonical: "mentoring",
                display: "Mentoring",
                target: "bullet",
                entry_ids: ["e1"],
                statement: "Mentored three junior backend engineers.",
                attested: true,
                has_number: true,
                needs_entry: false,
                created_at: "2026-01-02T00:00:00Z",
              },
            ]}
          />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await user.click(screen.getByLabelText(/Senior Engineer — Appgate/));

    expect(screen.getByRole("status")).toHaveTextContent(
      "This experience already has 2 added bullets",
    );
  });
});
