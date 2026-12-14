import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CityAssistant } from "@/features/assistant/CityAssistant";
import { SelectedAreaProvider } from "@/hooks/useSelectedArea";
import { createQueryClient } from "@/lib/queryClient";
import { ASSISTANT_COPY, assistantStarterQuestions } from "@/lib/presentation/labels";
import { ApiError } from "@/services/api";
import type { AreaListResponse } from "@/types";

vi.mock("next/navigation", () => {
  const params = new URLSearchParams("area=obour_city");
  return {
    useRouter: () => ({ replace: vi.fn() }),
    usePathname: () => "/dashboard",
    useSearchParams: () => params,
  };
});

const apiMocks = vi.hoisted(() => ({
  getAreas: vi.fn(),
  getAssistantStatus: vi.fn(),
  postAssistantChat: vi.fn(),
}));

vi.mock("@/services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/services/api")>();
  return {
    ...actual,
    getAreas: apiMocks.getAreas,
    getAssistantStatus: apiMocks.getAssistantStatus,
    postAssistantChat: apiMocks.postAssistantChat,
  };
});

const AREA_LIST: AreaListResponse = {
  count: 1,
  areas: [
    {
      area_id: "obour_city",
      name: "Obour City",
      arabic_name: "مدينة العبور",
      governorate: "Cairo",
      country: "Egypt",
      admin_level: "qism",
      admin_definition: "",
      source_pcodes: [],
      boundary_status: "verified",
      is_active: true,
      area_sqkm: 60.1,
      data_availability: {
        boundaries: true,
        accessibility: true,
        walkability: true,
        equity: true,
        isochrones: true,
      },
    },
  ],
};

function renderAssistant() {
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <SelectedAreaProvider>
        <CityAssistant />
      </SelectedAreaProvider>
    </QueryClientProvider>
  );
}

async function openPanel() {
  await waitFor(() => {
    expect(screen.getByRole("button", { name: ASSISTANT_COPY.button })).toBeInTheDocument();
  });
  fireEvent.click(screen.getByRole("button", { name: ASSISTANT_COPY.button }));
}

function typeQuestion(text: string) {
  const input = screen.getByLabelText(ASSISTANT_COPY.placeholder);
  fireEvent.change(input, { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: ASSISTANT_COPY.send }));
}

describe("CityAssistant", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.getAreas.mockResolvedValue(AREA_LIST);
  });

  it("stays hidden when the backend reports the assistant as disabled", async () => {
    apiMocks.getAssistantStatus.mockResolvedValue({ enabled: false });
    renderAssistant();

    await waitFor(() => expect(apiMocks.getAssistantStatus).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: ASSISTANT_COPY.button })).toBeNull();
  });

  it("shows starter questions for the selected city", async () => {
    apiMocks.getAssistantStatus.mockResolvedValue({ enabled: true });
    renderAssistant();
    await openPanel();

    const starters = assistantStarterQuestions("Obour City, Cairo");
    for (const question of starters) {
      expect(screen.getByRole("button", { name: question })).toBeInTheDocument();
    }
  });

  it("sends a typed question and shows the answer", async () => {
    apiMocks.getAssistantStatus.mockResolvedValue({ enabled: true });
    apiMocks.postAssistantChat.mockResolvedValue({
      answer: "About 65% of homes can reach food and groceries within 15 minutes.",
    });
    renderAssistant();
    await openPanel();

    typeQuestion("How easy is it to buy food here?");

    await waitFor(() =>
      expect(
        screen.getByText(/about 65% of homes can reach food and groceries/i)
      ).toBeInTheDocument()
    );
    expect(apiMocks.postAssistantChat).toHaveBeenCalledTimes(1);
    const [areaId, messages] = apiMocks.postAssistantChat.mock.calls[0];
    expect(areaId).toBe("obour_city");
    expect(messages).toEqual([
      { role: "user", content: "How easy is it to buy food here?" },
    ]);
  });

  it("shows a typing indicator while waiting", async () => {
    apiMocks.getAssistantStatus.mockResolvedValue({ enabled: true });
    let resolveAnswer: (value: { answer: string }) => void = () => {};
    apiMocks.postAssistantChat.mockImplementation(
      () => new Promise<{ answer: string }>((resolve) => {
        resolveAnswer = resolve;
      })
    );
    renderAssistant();
    await openPanel();

    typeQuestion("How walkable is Obour City?");

    await waitFor(() =>
      expect(screen.getByText(ASSISTANT_COPY.thinking)).toBeInTheDocument()
    );
    resolveAnswer({ answer: "It is fairly walkable." });
    await waitFor(() => expect(screen.getByText("It is fairly walkable.")).toBeInTheDocument());
  });

  it("shows an error with a working retry", async () => {
    apiMocks.getAssistantStatus.mockResolvedValue({ enabled: true });
    apiMocks.postAssistantChat
      .mockRejectedValueOnce(
        new ApiError({ status: 500, errorCode: "INTERNAL_ERROR", message: "boom" })
      )
      .mockResolvedValueOnce({ answer: "Food shops are reachable for most homes." });
    renderAssistant();
    await openPanel();

    typeQuestion("How easy is it to buy food here?");

    await waitFor(() => expect(screen.getByText(ASSISTANT_COPY.error)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: ASSISTANT_COPY.tryAgain }));

    await waitFor(() =>
      expect(screen.getByText("Food shops are reachable for most homes.")).toBeInTheDocument()
    );
    expect(apiMocks.postAssistantChat).toHaveBeenCalledTimes(2);
  });

  it("lays Arabic answers out right to left", async () => {
    apiMocks.getAssistantStatus.mockResolvedValue({ enabled: true });
    apiMocks.postAssistantChat.mockResolvedValue({
      answer: "حوالي ٦٥٪ من المنازل يمكنها الوصول إلى الطعام.",
    });
    renderAssistant();
    await openPanel();

    typeQuestion("هل يمكن الوصول إلى الطعام؟");

    const answer = await screen.findByText(/حوالي ٦٥٪/);
    expect(answer).toHaveAttribute("dir", "rtl");
  });

  it("always shows the data and privacy note", async () => {
    apiMocks.getAssistantStatus.mockResolvedValue({ enabled: true });
    renderAssistant();
    await openPanel();

    expect(screen.getByText(ASSISTANT_COPY.note)).toBeInTheDocument();
  });
});
