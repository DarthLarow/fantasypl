import { getRound, getSquadHistory, signPlayer } from "@/lib/api";

describe("api client", () => {
  beforeEach(() => {
    global.fetch = jest.fn();
  });

  it("getRound parses a successful response", async () => {
    (global.fetch as jest.Mock).mockResolvedValue({
      ok: true,
      json: async () => ({ round_index: 1, phase: "planning", season_complete: false, total_rounds: 5 }),
    });

    const result = await getRound();
    expect(result).toEqual({ round_index: 1, phase: "planning", season_complete: false, total_rounds: 5 });
    expect(global.fetch).toHaveBeenCalledWith("/api/round", expect.anything());
  });

  it("getSquadHistory defaults to the human manager", async () => {
    (global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ history: [] }) });
    await getSquadHistory();
    expect(global.fetch).toHaveBeenCalledWith("/api/squad/history?manager_id=default", expect.anything());
  });

  it("getSquadHistory passes a given manager_id through as a query param", async () => {
    (global.fetch as jest.Mock).mockResolvedValue({ ok: true, json: async () => ({ history: [] }) });
    await getSquadHistory("bot-1");
    expect(global.fetch).toHaveBeenCalledWith("/api/squad/history?manager_id=bot-1", expect.anything());
  });

  it("signPlayer throws with the backend's detail message on a 400", async () => {
    (global.fetch as jest.Mock).mockResolvedValue({
      ok: false,
      status: 400,
      json: async () => ({ detail: "DEF quota already full" }),
    });

    await expect(signPlayer("some-id")).rejects.toThrow("DEF quota already full");
  });
});
