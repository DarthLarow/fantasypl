"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { HeaderSeasonControl } from "@/components/HeaderSeasonControl";
import { TeamBlock } from "@/components/TeamBlock";
import { LiveMatches } from "@/components/LiveMatches";
import { AnalyticsPanel } from "@/components/AnalyticsPanel";
import { TransferMarket } from "@/components/TransferMarket";
import { ChatPanel } from "@/components/ChatPanel";
import { useRoundStream } from "@/hooks/useRoundStream";
import {
  advanceRound,
  getFixtures,
  getPlayers,
  getRound,
  getSquad,
  getSquadHistory,
  getStandings,
  releasePlayer,
  resetSeason,
  rotate,
  sendChatMessage,
  setCaptain,
  setFormation,
  signPlayer,
  unwatchPlayer,
  watchPlayer,
} from "@/lib/api";
import type {
  ChatResponse,
  Fixture,
  ManagerHistory,
  PlayerSummary,
  Position,
  PositionFilter,
  RoundState,
  Squad,
  StandingsEntry,
} from "@/lib/types";

const HUMAN_MANAGER_ID = "default";

// Must match backend/app/main.py's PLAYBACK_SECONDS — the fixed window the
// backend paces a live round's events over. Once that long has passed since
// the round went live, every event is guaranteed to have been delivered, so
// it's safe to auto-advance to results without the user clicking.
const PLAYBACK_SECONDS_MS = 30_000;

// Points History (KNOWN_ISSUES.md #18) plots every manager, not just the
// human — GET /squad/history only returns one manager's rounds at a time, so
// fetch each manager's history in parallel and pair it back up with their name.
async function fetchAllHistory(managers: StandingsEntry[]): Promise<ManagerHistory[]> {
  const results = await Promise.all(managers.map((m) => getSquadHistory(m.manager_id)));
  return managers.map((m, i) => ({
    manager_id: m.manager_id,
    manager_name: m.name,
    entries: results[i].history,
  }));
}

export default function Home() {
  const [round, setRound] = useState<RoundState | null>(null);
  const [fixtures, setFixtures] = useState<Fixture[]>([]);
  const [selectedManagerId, setSelectedManagerId] = useState(HUMAN_MANAGER_ID);
  const [squad, setSquad] = useState<Squad | null>(null);
  const [players, setPlayers] = useState<PlayerSummary[]>([]);
  const [standings, setStandings] = useState<StandingsEntry[]>([]);
  const [history, setHistory] = useState<ManagerHistory[]>([]);
  const [positionFilter, setPositionFilter] = useState<PositionFilter>("ALL");
  const marketRef = useRef<HTMLDivElement>(null);
  const liveMatchesRef = useRef<HTMLDivElement>(null);
  const analyticsRef = useRef<HTMLDivElement>(null);

  const { events, connectionStatus, resetEvents } = useRoundStream();

  const loadAll = useCallback(async () => {
    const [roundRes, fixturesRes, squadRes, playersRes, standingsRes] = await Promise.all([
      getRound(),
      getFixtures(),
      getSquad(HUMAN_MANAGER_ID),
      getPlayers(),
      getStandings(),
    ]);
    const historyRes = await fetchAllHistory(standingsRes.standings);
    setRound(roundRes);
    setFixtures(fixturesRes.fixtures);
    setSelectedManagerId(HUMAN_MANAGER_ID);
    setSquad(squadRes);
    setPlayers(playersRes.players);
    setStandings(standingsRes.standings);
    setHistory(historyRes);
  }, []);

  useEffect(() => {
    // Fetch-on-mount with no cache/data-fetching library in this stack — the
    // eventual setState calls inside loadAll() are the standard, unavoidable
    // shape for this pattern.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadAll();
  }, [loadAll]);

  const handleSelectManager = async (managerId: string) => {
    setSelectedManagerId(managerId);
    const s = await getSquad(managerId);
    setSquad(s);
  };

  const handleSetFormation = async (formation: string) => {
    const s = await setFormation(formation);
    setSquad(s);
  };

  const handleSetCaptain = async (playerId: string) => {
    const s = await setCaptain(playerId);
    setSquad(s);
  };

  const handleRotate = async (playerIn: string, playerOut: string) => {
    const s = await rotate(playerIn, playerOut);
    setSquad(s);
  };

  const handleSign = async (playerId: string) => {
    const s = await signPlayer(playerId);
    setSquad(s);
    const playersRes = await getPlayers();
    setPlayers(playersRes.players);
  };

  const handleRelease = async (playerId: string) => {
    const s = await releasePlayer(playerId);
    setSquad(s);
    const playersRes = await getPlayers();
    setPlayers(playersRes.players);
  };

  const handleWatch = async (playerId: string) => {
    await watchPlayer(playerId);
    const playersRes = await getPlayers();
    setPlayers(playersRes.players);
  };

  const handleUnwatch = async (playerId: string) => {
    await unwatchPlayer(playerId);
    const playersRes = await getPlayers();
    setPlayers(playersRes.players);
  };

  const handleAdvance = useCallback(async () => {
    // planning -> live_round is the only transition that starts a new live
    // simulation — clear the previous round's leftover events (stale scores
    // and feed entries) as early as possible, before this round's events
    // start arriving over the already-open SSE connection. Scroll to the
    // Live Matches block right away too, before advanceRound() resolves and
    // events start streaming in, so the user is already looking at the
    // right place when the "match" kicks off. Likewise, live_round ->
    // results is the transition that finalizes standings/history — scroll to
    // the Analytics block right away so the user sees the updated table.
    const startingNewLiveRound = round?.phase === "planning";
    const finishingLiveRound = round?.phase === "live_round";
    if (startingNewLiveRound) {
      liveMatchesRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (finishingLiveRound) {
      analyticsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    await advanceRound();
    if (startingNewLiveRound) resetEvents();
    const [roundRes, standingsRes, fixturesRes, squadRes] = await Promise.all([
      getRound(),
      getStandings(),
      getFixtures(),
      getSquad(selectedManagerId),
    ]);
    setRound(roundRes);
    setStandings(standingsRes.standings);
    setFixtures(fixturesRes.fixtures);
    setSquad(squadRes);
    if (roundRes.phase === "results") {
      const [historyRes, playersRes] = await Promise.all([
        fetchAllHistory(standingsRes.standings),
        getPlayers(),
      ]);
      setHistory(historyRes);
      setPlayers(playersRes.players);
    }
  }, [round, selectedManagerId, resetEvents]);

  useEffect(() => {
    // Auto-advance live_round -> results once the backend's own playback
    // window has fully elapsed, so a user who just watches the match doesn't
    // have to remember to click "Calculate Results" themselves — clicking it
    // manually (to skip ahead) still works at any time and just cancels this
    // timer via the phase change on the next render.
    if (round?.phase !== "live_round") return;
    const timer = setTimeout(() => {
      handleAdvance().catch(() => {
        // Best-effort: on failure the user can still click "Calculate
        // Results" manually — nothing else to do here.
      });
    }, PLAYBACK_SECONDS_MS);
    return () => clearTimeout(timer);
  }, [round?.phase, handleAdvance]);

  const handleEmptySlotClick = (position: Position, isStarting: boolean) => {
    if (isStarting) setPositionFilter(position);
    marketRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const handleReset = async () => {
    await resetSeason();
    resetEvents();
    await loadAll();
  };

  const handleChatSend = async (message: string): Promise<ChatResponse> => {
    const response = await sendChatMessage(message);
    const [freshSquad, playersRes, standingsRes] = await Promise.all([
      getSquad(HUMAN_MANAGER_ID),
      getPlayers(),
      getStandings(),
    ]);
    if (selectedManagerId === HUMAN_MANAGER_ID) setSquad(freshSquad);
    setPlayers(playersRes.players);
    setStandings(standingsRes.standings);
    return response;
  };

  if (!round || !squad) {
    return (
      <div className="min-h-screen bg-bg-base flex items-center justify-center">
        <p className="text-text-muted text-sm">Loading FantasyPL…</p>
      </div>
    );
  }

  const humanBudget = standings.find((s) => s.manager_id === HUMAN_MANAGER_ID)?.budget_remaining ?? 0;
  const playerPoints = Object.fromEntries(players.map((p) => [p.id, p.season_points]));

  return (
    <div className="min-h-screen bg-bg-base p-6 flex flex-col gap-6">
      <HeaderSeasonControl
        round={round}
        standings={standings}
        budgetRemaining={humanBudget}
        connectionStatus={connectionStatus}
        onAdvance={handleAdvance}
        onReset={handleReset}
      />

      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_340px] gap-6 items-start">
        <div className="flex flex-col gap-6 min-w-0">
          <TeamBlock
            managers={standings}
            selectedManagerId={selectedManagerId}
            onSelectManager={handleSelectManager}
            squad={squad}
            isOwnSquad={selectedManagerId === HUMAN_MANAGER_ID}
            onSetFormation={handleSetFormation}
            onSetCaptain={handleSetCaptain}
            onRotate={handleRotate}
            onRelease={handleRelease}
            onEmptySlotClick={handleEmptySlotClick}
          />

          <div ref={liveMatchesRef}>
            <LiveMatches fixtures={fixtures} events={events} players={players} roundPhase={round.phase} />
          </div>
          <div ref={analyticsRef}>
            <AnalyticsPanel squad={squad} standings={standings} history={history} playerPoints={playerPoints} />
          </div>

          <div ref={marketRef}>
            <TransferMarket
              players={players}
              positionFilter={positionFilter}
              onPositionFilterChange={setPositionFilter}
              onSign={handleSign}
              onWatch={handleWatch}
              onUnwatch={handleUnwatch}
            />
          </div>
        </div>

        <div className="xl:sticky xl:top-6">
          <ChatPanel onSend={handleChatSend} />
        </div>
      </div>
    </div>
  );
}
