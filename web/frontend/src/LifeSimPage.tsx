import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import type { Locale } from "./i18n";

type RunStatus = "queued" | "running" | "done" | "failed" | "stopped";
type ViewMode = "graph" | "split" | "workbench";
type StepKey = "seed" | "cast" | "simulation" | "report" | "interaction";
type ThemeMode = "dark" | "light";

type RunRow = {
  run_id: string;
  kind: "base" | "branch";
  status: RunStatus;
  step: string;
  progress: number;
  created_at: number;
  updated_at: number;
  started_at?: number | null;
  finished_at?: number | null;
  base_run_id?: string | null;
  birth_iso?: string | null;
  locale: string;
  title: string;
  last_error?: string | null;
  queue_position?: number | null;
  queue_size?: number | null;
  elapsed_seconds?: number | null;
  eta_seconds?: number | null;
  estimated_wait_seconds?: number | null;
  running_run_id?: string | null;
};

function parseRunIdFromPathname(pathname: string): string {
  const parts = pathname.split("/").filter(Boolean);
  const base = parts.indexOf("life-sim");
  if (base < 0) return "";
  const i = parts.indexOf("process");
  if (i >= 0 && parts[i + 1]) return parts[i + 1];
  const j = parts.indexOf("run");
  if (j >= 0 && parts[j + 1]) return parts[j + 1];
  const candidate = parts[base + 1] || "";
  if (!candidate || candidate === "process" || candidate === "run") return "";
  return candidate;
  return "";
}

function stepOrder(step: string): StepKey {
  const s = (step || "").toLowerCase();
  if (s.includes("cast")) return "cast";
  if (s.includes("sim")) return "simulation";
  if (s.includes("report")) return "report";
  if (s.includes("done")) return "report";
  if (s.includes("interaction")) return "interaction";
  return "seed";
}

export default function LifeSimPage(props: {
  locale: Locale;
  theme: ThemeMode;
  onFlipTheme: () => void;
  onFlipLocale: () => void;
}) {
  const { locale, theme, onFlipTheme, onFlipLocale } = props;
  const runId =
    typeof window === "undefined" ? "" : parseRunIdFromPathname(window.location.pathname);
  const baseId =
    typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("base") ?? "" : "";

  const [run, setRun] = useState<RunRow | null>(null);
  const [result, setResult] = useState<any>(null);
  const [graph, setGraph] = useState<any>(null);
  const [timeline, setTimeline] = useState<any>(null);
  const [report, setReport] = useState<string>("");
  const [seedObj, setSeedObj] = useState<any>(null);
  const [personasObj, setPersonasObj] = useState<any>(null);
  const [viewMode, setViewMode] = useState<ViewMode>("workbench");
  const [activeStep, setActiveStep] = useState<StepKey>("seed");
  const [actions, setActions] = useState<any[]>([]);
  const [cursor, setCursor] = useState(0);
  const cursorRef = useRef(0);
  const seqRef = useRef(0);
  const [recentRuns, setRecentRuns] = useState<RunRow[]>([]);
  const [selectedStage, setSelectedStage] = useState<number>(0);
  const [cfPoint, setCfPoint] = useState("");
  const [cfText, setCfText] = useState("");
  const [cfBusy, setCfBusy] = useState(false);
  const [diff, setDiff] = useState<any>(null);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [chatLog, setChatLog] = useState<{ role: "user" | "assistant"; content: string }[]>([]);
  const [liveGraph, setLiveGraph] = useState<any>(null);
  const [graphHotId, setGraphHotId] = useState<string>("");
  const [graphHotEdge, setGraphHotEdge] = useState<{ source: string; target: string } | null>(null);

  const dbgRef = useRef<{ lastStatus: string; lastStep: string; lastProgress: number; lastCursor: number }>({
    lastStatus: "",
    lastStep: "",
    lastProgress: -1,
    lastCursor: -1,
  });

  const actionsEndRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    actionsEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [actions.length]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    // #region debug-point C:life-sim-locale-theme
    fetch("http://127.0.0.1:7777/event", {
      method: "POST",
      body: JSON.stringify({
        sessionId: "life-sim-e2e-audit",
        runId: "audit",
        hypothesisId: "C",
        location: "LifeSimPage.tsx:mount",
        msg: "[DEBUG] life-sim mount locale/theme",
        ts: Date.now(),
        data: { run_id: runId, locale_prop: locale, html_theme: document.documentElement.dataset.theme || "" },
      }),
    }).catch(() => {});
    // #endregion
  }, [runId, locale]);

  useEffect(() => {
    if (!runId) return;
    let cancelled = false;
    const tick = async () => {
      try {
        const res = await fetch(`/api/life-sim/run/${encodeURIComponent(runId)}`);
        if (!res.ok) return;
        const data = (await res.json()) as { run: RunRow };
        if (cancelled) return;
        setRun(data.run);
        setActiveStep(stepOrder(data.run.step));
        const st = String(data.run.status || "");
        const sp = String(data.run.step || "");
        const pr = Number(data.run.progress ?? -1);
        if (dbgRef.current.lastStatus !== st || dbgRef.current.lastStep !== sp || Math.abs(dbgRef.current.lastProgress - pr) > 0.01) {
          dbgRef.current.lastStatus = st;
          dbgRef.current.lastStep = sp;
          dbgRef.current.lastProgress = pr;
          // #region debug-point B:run-poll
          fetch("http://127.0.0.1:7777/event", {
            method: "POST",
            body: JSON.stringify({
              sessionId: "life-sim-e2e-audit",
              runId: "audit",
              hypothesisId: "B",
              location: "LifeSimPage.tsx:pollRun",
              msg: "[DEBUG] life-sim run polled",
              ts: Date.now(),
              data: { run_id: runId, status: st, step: sp, progress: pr },
            }),
          }).catch(() => {});
          // #endregion
        }
      } catch {
      }
    };
    void tick();
    const timer = window.setInterval(tick, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [runId]);

  useEffect(() => {
    if (!runId) return;
    let aborted = false;
    const load = async () => {
      try {
        const res = await fetch(`/api/life-sim/run/${encodeURIComponent(runId)}/seed`);
        if (!res.ok) return;
        const data = await res.json();
        if (aborted) return;
        setSeedObj(data?.seed ?? null);
      } catch {
      }
    };
    void load();
    return () => {
      aborted = true;
    };
  }, [runId]);

  useEffect(() => {
    if (!runId) return;
    let aborted = false;
    let tries = 0;
    const load = async () => {
      try {
        const res = await fetch(`/api/life-sim/run/${encodeURIComponent(runId)}/personas`);
        if (!res.ok) return;
        const data = await res.json();
        if (aborted) return;
        setPersonasObj(data?.personas ?? null);
        tries += 1;
      } catch {
        tries += 1;
      }
    };
    void load();
    const timer = window.setInterval(() => {
      if (tries >= 8) return;
      void load();
    }, 1200);
    return () => {
      aborted = true;
      window.clearInterval(timer);
    };
  }, [runId]);

  useEffect(() => {
    let cancelled = false;
    const tick = async () => {
      try {
        const res = await fetch(`/api/life-sim/runs?limit=10`);
        if (!res.ok) return;
        const data = (await res.json()) as { runs?: RunRow[] };
        if (cancelled) return;
        setRecentRuns(Array.isArray(data.runs) ? data.runs : []);
      } catch {
      }
    };
    void tick();
    const timer = window.setInterval(tick, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (!runId) return;
    let aborted = false;
    const load = async () => {
      try {
        const res = await fetch(`/api/life-sim/run/${encodeURIComponent(runId)}/result`);
        if (!res.ok) return;
        const data = await res.json();
        if (aborted) return;
        setResult(data);
        setGraph(data.graph ?? null);
        setTimeline(data.timeline ?? null);
        setReport(String(data.report ?? ""));
        // #region debug-point B:result-poll
        fetch("http://127.0.0.1:7777/event", {
          method: "POST",
          body: JSON.stringify({
            sessionId: "life-sim-e2e-audit",
            runId: "audit",
            hypothesisId: "B",
            location: "LifeSimPage.tsx:pollResult",
            msg: "[DEBUG] life-sim result polled",
            ts: Date.now(),
            data: {
              run_id: runId,
              graph_nodes: Array.isArray(data?.graph?.nodes) ? data.graph.nodes.length : 0,
              graph_edges: Array.isArray(data?.graph?.edges) ? data.graph.edges.length : 0,
              timeline_stages: Array.isArray(data?.timeline?.stages) ? data.timeline.stages.length : 0,
              report_len: String(data?.report ?? "").length,
            },
          }),
        }).catch(() => {});
        // #endregion
      } catch {
      }
    };
    void load();
    const timer = window.setInterval(load, 2500);
    return () => {
      aborted = true;
      window.clearInterval(timer);
    };
  }, [runId]);

  useEffect(() => {
    ensureSkeletonGraph({ stages: timeline?.stages });
  }, [seedObj, personasObj, timeline?.stages?.length]);

  useEffect(() => {
    if (!runId) return;
    let stopped = false;
    const poll = async () => {
      if (stopped) return;
      try {
        const cur = cursorRef.current || 0;
        const res = await fetch(
          `/api/life-sim/run/${encodeURIComponent(runId)}/actions?cursor=${cur}`,
        );
        if (!res.ok) return;
        const data = (await res.json()) as { cursor?: number; lines?: string[] };
        const nextCursor = typeof data.cursor === "number" ? data.cursor : cur;
        const lines = Array.isArray(data.lines) ? data.lines : [];
        if (nextCursor !== cur) {
          cursorRef.current = nextCursor;
          setCursor(nextCursor);
        }
        if (lines.length) {
          const parsed: any[] = [];
          for (const ln of lines) {
            const s = String(ln ?? "").trim();
            if (!s) continue;
            try {
              parsed.push({ ...JSON.parse(s), _seq: seqRef.current++ });
            } catch {
              parsed.push({ type: "raw", text: s, _seq: seqRef.current++ });
            }
          }
          if (parsed.length) {
            setActions((p) => [...p, ...parsed]);
            for (const a of parsed) applyActionToLiveGraph(a);
          }
        }
        if (dbgRef.current.lastCursor !== nextCursor && nextCursor >= 0) {
          dbgRef.current.lastCursor = nextCursor;
          // #region debug-point B:actions-poll
          fetch("http://127.0.0.1:7777/event", {
            method: "POST",
            body: JSON.stringify({
              sessionId: "life-sim-e2e-audit",
              runId: "audit",
              hypothesisId: "B",
              location: "LifeSimPage.tsx:pollActions",
              msg: "[DEBUG] life-sim actions polled",
              ts: Date.now(),
              data: { run_id: runId, next_cursor: nextCursor, got: lines.length },
            }),
          }).catch(() => {});
          // #endregion
        }
      } catch {
      }
    };
    void poll();
    const timer = window.setInterval(poll, 1200);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [runId]);

  useEffect(() => {
    if (!runId || !baseId) return;
    let aborted = false;
    const load = async () => {
      try {
        const res = await fetch(
          `/api/life-sim/run/${encodeURIComponent(runId)}/diff?base=${encodeURIComponent(baseId)}`,
        );
        if (!res.ok) return;
        const data = await res.json();
        if (aborted) return;
        setDiff(data);
      } catch {
      }
    };
    void load();
    return () => {
      aborted = true;
    };
  }, [runId, baseId]);

  const lastAction = useMemo(() => {
    for (let i = actions.length - 1; i >= 0; i -= 1) {
      const a = actions[i];
      const t = String(a?.type ?? "");
      if (t === "agent_action" || t === "moderator" || t === "skeptic" || t === "reconcile" || t === "run_state")
        return a;
    }
    return null;
  }, [actions]);

  function parseModeratorBlock(text: string) {
    const out: any = {};
    const lines = String(text || "")
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);
    for (const ln of lines) {
      if (ln.startsWith("阶段主题：")) out.stage_title = ln.slice("阶段主题：".length).trim();
      if (ln.startsWith("被采纳事件：")) out.adopted_event = ln.slice("被采纳事件：".length).trim();
      if (ln.startsWith("核心风险：")) out.core_risk = ln.slice("核心风险：".length).trim();
      if (ln.startsWith("关键机会：")) out.key_opportunity = ln.slice("关键机会：".length).trim();
      if (ln.startsWith("状态增量：")) out.state_delta = ln.slice("状态增量：".length).trim();
      if (ln.startsWith("证据链：")) out.evidence = ln.slice("证据链：".length).trim();
    }
    return out;
  }

  function ensureSkeletonGraph(opts: { stages?: any[]; ensureUpToStage?: number } = {}) {
    const personasRaw = personasObj?.personas ?? personasObj;
    const list = personasRaw?.personas ?? personasRaw;
    const personaList = Array.isArray(list) ? list : [];
    const stageTitles = Array.isArray(opts.stages) && opts.stages.length ? opts.stages : null;
    const stageCount = Math.max(
      stageTitles ? stageTitles.length : 0,
      typeof opts.ensureUpToStage === "number" ? opts.ensureUpToStage + 1 : 0,
      6,
    );
    const personaTotal = personaList.length;
    const personaShown = Math.min(personaTotal, 80);
    const hash = (s: string) => {
      let h = 2166136261;
      for (let i = 0; i < s.length; i += 1) h = (h ^ s.charCodeAt(i)) * 16777619;
      return (h >>> 0) / 4294967295;
    };
    const personaHue = (key: string) => {
      const v = hash(key || "p");
      return Math.round(v * 360);
    };
    const personaColor = (key: string, alpha: number) => `hsla(${personaHue(key)} 52% 72% / ${alpha})`;
    setLiveGraph((prev: any) => {
      if (prev?.__kind === "live_skeleton") {
        const curStages = Array.isArray(prev?.__stages) ? prev.__stages.length : 0;
        const curPersonaShown = typeof prev?.__persona_shown === "number" ? Number(prev.__persona_shown) : 0;
        if (curStages >= stageCount && curPersonaShown >= personaShown) return prev;
      }
      const nodes: any[] = [];
      const edges: any[] = [];
      const coords: any = {};
      nodes.push({ id: "seed", label: "Seed", group: "core" });
      coords.seed = { x: 60, y: 50 };
      const maxRows = 28;
      const colW = 140;
      const cols = personaShown > 0 ? Math.max(1, Math.ceil(personaShown / maxRows)) : 0;
      const px0 = 90;
      const py0 = 120;
      const pyStep = 14;
      for (let i = 0; i < personaShown; i += 1) {
        const p = personaList[i];
        const key = String(p?.key ?? p?.name ?? `p${i}`);
        const id = `persona:${key}`;
        nodes.push({ id, label: String(p?.name ?? key), group: "persona", color: personaColor(key, 0.75) });
        const col = Math.floor(i / maxRows);
        const row = i % maxRows;
        coords[id] = { x: px0 + col * colW, y: py0 + row * pyStep };
        edges.push({ source: "seed", target: id, kind: "seed", color: personaColor(key, 0.22) });
      }
      const sx = px0 + Math.max(1, cols) * colW + 80;
      const sy0 = 110;
      const syStep = 64;
      for (let i = 0; i < stageCount; i += 1) {
        const title = stageTitles ? String(stageTitles[i]?.title ?? `Stage ${i + 1}`) : `Stage ${i + 1}`;
        const id = `stage:${i}`;
        nodes.push({ id, label: title, group: "stage", color: "rgba(148,163,184,0.72)" });
        coords[id] = { x: sx, y: sy0 + i * syStep };
      }
      for (let i = 0; i < personaShown; i += 1) {
        const p = personaList[i];
        const key = String(p?.key ?? p?.name ?? `p${i}`);
        const pid = `persona:${key}`;
        const col = personaColor(key, 0.16);
        for (let j = 0; j < stageCount; j += 1) edges.push({ source: pid, target: `stage:${j}`, kind: "persona", color: col });
      }
      edges.push({ source: "seed", target: "stage:0", kind: "core", color: "rgba(148,163,184,0.28)" });
      for (let i = 0; i + 1 < stageCount; i += 1)
        edges.push({ source: `stage:${i}`, target: `stage:${i + 1}`, kind: "stage", color: "rgba(148,163,184,0.24)" });
      const layout = { stageX: sx, eventX: sx + 160, actX: sx + 190 };
      const fitId = `${personaShown}:${stageCount}:${layout.stageX}`;
      return {
        __kind: "live_skeleton",
        __fit_id: fitId,
        __full_net: true,
        __stages: new Array(stageCount).fill(0),
        __persona_total: personaTotal,
        __persona_shown: personaShown,
        __layout: layout,
        nodes,
        edges,
        coords,
      };
    });
  }

  function applyActionToLiveGraph(a: any) {
    const t = String(a?.type ?? "");
    const sidx = typeof a?.stage_index === "number" ? Number(a.stage_index) : null;
    const ridx = typeof a?.round_index === "number" ? Number(a.round_index) : null;
    const step = String(a?.step ?? "");
    if (typeof sidx === "number") ensureSkeletonGraph({ stages: timeline?.stages, ensureUpToStage: sidx });
    const stageId = typeof sidx === "number" ? `stage:${sidx}` : "";
    const pk = String(a?.persona_key ?? a?.persona_name ?? "");
    const personaId = pk ? `persona:${pk}` : "";
    if (t === "run_state") {
      const stagesLen = Array.isArray(timeline?.stages) ? timeline.stages.length : 0;
      if (step.includes("sim")) setGraphHotId(stagesLen > 0 ? "stage:0" : "seed");
      else if (step.includes("report")) setGraphHotId(stagesLen > 0 ? `stage:${Math.max(0, stagesLen - 1)}` : "seed");
      else setGraphHotId("seed");
      setGraphHotEdge(null);
    } else if (personaId) {
      setGraphHotId(personaId);
      setGraphHotEdge(stageId ? { source: personaId, target: stageId } : null);
    } else if (stageId) {
      setGraphHotId(stageId);
      setGraphHotEdge(null);
    } else if (t === "error") {
      setGraphHotId("seed");
      setGraphHotEdge(null);
    }
    setLiveGraph((prev: any) => {
      if (!prev?.coords || !Array.isArray(prev.nodes) || !Array.isArray(prev.edges)) return prev;
      const nodes = [...prev.nodes];
      const edges = [...prev.edges];
      const coords = { ...prev.coords };
      const stageC = stageId && coords[stageId] ? coords[stageId] : null;

      if (t === "agent_action") {
        if (stageC) {
          if (!prev?.__full_net && personaId && stageId) {
            let has = false;
            for (const e of edges) {
              if (String(e.source) === personaId && String(e.target) === stageId) {
                has = true;
                break;
              }
            }
            if (!has) edges.push({ source: personaId, target: stageId });
          }
          const seq = typeof a?._seq === "number" ? Number(a._seq) : seqRef.current++;
          const id = `act:${seq}`;
          const label = String(a?.persona_name ?? a?.persona_key ?? "agent");
          nodes.push({ id, label, group: "event" });
          const k = ((seq % 18) + 18) % 18;
          const actX = typeof prev?.__layout?.actX === "number" ? Number(prev.__layout.actX) : 420;
          coords[id] = { x: actX + (k % 3) * 18, y: stageC.y - 26 + Math.floor(k / 3) * 6 };
          edges.push({ source: stageId, target: id, kind: "event", color: "rgba(139,92,246,0.22)" });
          const keep = 70;
          const keepSet = new Set<string>();
          for (let i = nodes.length - 1; i >= 0; i -= 1) {
            const nid = String(nodes[i].id);
            if (!nid.startsWith("act:")) continue;
            keepSet.add(nid);
            if (keepSet.size >= keep) break;
          }
          const filteredNodes = nodes.filter((n) => !String(n.id).startsWith("act:") || keepSet.has(String(n.id)));
          const filteredCoords: any = {};
          for (const k2 of Object.keys(coords)) {
            if (!k2.startsWith("act:") || keepSet.has(k2)) filteredCoords[k2] = coords[k2];
          }
          const filteredEdges = edges.filter((e) => !String(e.target).startsWith("act:") || keepSet.has(String(e.target)));
          return { ...prev, nodes: filteredNodes, edges: filteredEdges, coords: filteredCoords };
        }
      }

      if (t === "moderator" || t === "reconcile") {
        if (stageC && typeof sidx === "number") {
          const parsed = parseModeratorBlock(String(a?.text ?? ""));
          const base = typeof ridx === "number" ? `s${sidx}r${ridx}` : `s${sidx}`;
          const id = `event:${base}`;
          const label = String(parsed.adopted_event || parsed.stage_title || "").trim() || (locale === "zh" ? "事件" : "Event");
          if (!coords[id]) {
            nodes.push({ id, label, group: "event", color: "rgba(139,92,246,0.62)" });
            const eventX = typeof prev?.__layout?.eventX === "number" ? Number(prev.__layout.eventX) : 410;
            coords[id] = {
              x: eventX,
              y: stageC.y + (typeof ridx === "number" ? 18 + ridx * 10 : 20),
            };
            edges.push({ source: stageId, target: id, kind: "event", color: "rgba(139,92,246,0.24)" });
          } else {
            for (let i = 0; i < nodes.length; i += 1) {
              if (String(nodes[i].id) === id) nodes[i] = { ...nodes[i], label };
            }
          }
          setGraphHotId(id);
          setGraphHotEdge(stageId ? { source: stageId, target: id } : null);
        }
      }

      if (t === "skeptic") {
        if (stageId) {
          setGraphHotId(stageId);
          setGraphHotEdge(null);
        }
      }

      if (t === "error") {
        const seq = typeof a?._seq === "number" ? Number(a._seq) : seqRef.current++;
        const id = `error:${seq}`;
        const label = locale === "zh" ? "错误" : "Error";
        if (!coords[id]) {
          nodes.push({ id, label, group: "event" });
          const seedC = coords.seed ?? { x: 70, y: 50 };
          coords[id] = { x: seedC.x + 140, y: seedC.y - 20 };
          edges.push({ source: "seed", target: id, kind: "event", color: "rgba(239,68,68,0.26)" });
        }
        const keep = 5;
        const keepSet = new Set<string>();
        for (let i = nodes.length - 1; i >= 0; i -= 1) {
          const nid = String(nodes[i].id);
          if (!nid.startsWith("error:")) continue;
          keepSet.add(nid);
          if (keepSet.size >= keep) break;
        }
        const filteredNodes = nodes.filter((n) => !String(n.id).startsWith("error:") || keepSet.has(String(n.id)));
        const filteredCoords: any = {};
        for (const k2 of Object.keys(coords)) {
          if (!k2.startsWith("error:") || keepSet.has(k2)) filteredCoords[k2] = coords[k2];
        }
        const filteredEdges = edges.filter((e) => !String(e.target).startsWith("error:") || keepSet.has(String(e.target)));
        return { ...prev, nodes: filteredNodes, edges: filteredEdges, coords: filteredCoords };
      }
      return { ...prev, nodes, edges, coords };
    });
  }

  const liveHint = useMemo(() => {
    if (!lastAction) return "";
    const t = String(lastAction.type ?? "");
    if (t === "run_state") return String(lastAction.step ?? "");
    const s =
      typeof lastAction.stage_index === "number"
        ? locale === "zh"
          ? `阶段 ${lastAction.stage_index + 1}`
          : `stage ${lastAction.stage_index + 1}`
        : "";
    const r =
      typeof lastAction.round_index === "number"
        ? locale === "zh"
          ? `回合 ${lastAction.round_index + 1}`
          : `round ${lastAction.round_index + 1}`
        : "";
    const p = lastAction.persona_name ? String(lastAction.persona_name) : "";
    const parts = [t, s, r, p].filter(Boolean);
    return parts.join(" · ");
  }, [lastAction, locale]);

  const L = (zh: string, en: string) => (locale === "zh" ? zh : en);

  const statusLabel = (s: string) => {
    if (locale !== "zh") return s;
    if (s === "queued") return "排队中";
    if (s === "running") return "运行中";
    if (s === "done") return "已完成";
    if (s === "failed") return "失败";
    if (s === "stopped") return "已停止";
    return s;
  };

  const fmtDur = (sec?: number | null) => {
    const s = Number(sec ?? 0);
    if (!Number.isFinite(s) || s <= 0) return "";
    const t = Math.round(s);
    const h = Math.floor(t / 3600);
    const m = Math.floor((t % 3600) / 60);
    const ss = t % 60;
    const pad = (n: number) => String(n).padStart(2, "0");
    return h > 0 ? `${h}:${pad(m)}:${pad(ss)}` : `${m}:${pad(ss)}`;
  };

  const stages = useMemo(() => {
    const list = (timeline?.stages ?? []) as any[];
    return Array.isArray(list) ? list : [];
  }, [timeline]);

  const latestEventId = useMemo(() => {
    let bestStage: any = null;
    for (let i = 0; i < stages.length; i += 1) {
      const s = stages[i];
      const rounds = Array.isArray(s?.rounds) ? s.rounds : [];
      if (rounds.length) bestStage = s;
    }
    if (!bestStage) return "";
    const rounds = Array.isArray(bestStage.rounds) ? bestStage.rounds : [];
    const last = rounds.length ? rounds[rounds.length - 1] : null;
    const stageIndex = Number(bestStage.stage_index);
    const roundIndex = Number(last?.round_index);
    if (!Number.isFinite(stageIndex) || !Number.isFinite(roundIndex)) return "";
    return `event:s${stageIndex}r${roundIndex}`;
  }, [stages]);

  const stageDetail = useMemo(() => {
    const s = stages[selectedStage] ?? null;
    if (!s) return { title: "", moderator: "" };
    const title = String(s.title ?? "");
    const rounds = Array.isArray(s.rounds) ? s.rounds : [];
    const last = rounds.length > 0 ? rounds[rounds.length - 1] : null;
    const moderator = last ? String(last.moderator ?? "") : "";
    return { title, moderator };
  }, [stages, selectedStage]);

  const stageRounds = useMemo(() => {
    const s = stages[selectedStage] ?? null;
    const rounds = Array.isArray(s?.rounds) ? s.rounds : [];
    return rounds as any[];
  }, [stages, selectedStage]);

  const personaList = useMemo(() => {
    const raw = personasObj?.personas ?? personasObj;
    const list = raw?.personas ?? raw;
    return Array.isArray(list) ? (list as any[]) : [];
  }, [personasObj]);

  async function stopRun() {
    if (!runId) return;
    await fetch(`/api/life-sim/run/${encodeURIComponent(runId)}/stop`, { method: "POST" });
  }

  async function resumeRun() {
    if (!runId) return;
    await fetch(`/api/life-sim/run/${encodeURIComponent(runId)}/resume`, { method: "POST" });
  }

  async function createBranch() {
    if (!runId || cfBusy) return;
    setCfBusy(true);
    try {
      const res = await fetch(`/api/life-sim/run/${encodeURIComponent(runId)}/branch`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          injection_point: cfPoint || "unknown",
          injection_text: cfText || "",
          locale,
          config: { mode: "bounded_30m" },
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      const data = (await res.json()) as { run_id?: string };
      const branchId = String(data.run_id ?? "");
      if (!branchId) return;
      window.location.assign(
        `/life-sim/process/${encodeURIComponent(branchId)}?base=${encodeURIComponent(runId)}`,
      );
    } finally {
      setCfBusy(false);
    }
  }

  async function sendChat() {
    if (!runId || chatBusy || !chatInput.trim()) return;
    const text = chatInput.trim();
    setChatInput("");
    setChatLog((p) => [...p, { role: "user", content: text }]);
    setChatBusy(true);
    try {
      const res = await fetch(`/api/life-sim/run/${encodeURIComponent(runId)}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, locale }),
      });
      if (!res.ok) throw new Error(await res.text());
      const data = (await res.json()) as { reply?: string };
      setChatLog((p) => [...p, { role: "assistant", content: String(data.reply ?? "") }]);
    } catch {
      setChatLog((p) => [...p, { role: "assistant", content: locale === "zh" ? "对话失败" : "Chat failed" }]);
    } finally {
      setChatBusy(false);
    }
  }

  const stepTabs: { key: StepKey; labelZh: string; labelEn: string }[] = [
    { key: "seed", labelZh: "第1步 种子", labelEn: "Step 1 Seed" },
    { key: "cast", labelZh: "第2步 角色", labelEn: "Step 2 Cast" },
    { key: "simulation", labelZh: "第3步 推演", labelEn: "Step 3 Simulation" },
    { key: "report", labelZh: "第4步 报告", labelEn: "Step 4 Report" },
    { key: "interaction", labelZh: "第5步 追问", labelEn: "Step 5 Interaction" },
  ];

  return (
    <div className="life-sim-shell">
      <div className="life-sim-topbar">
        <div className="life-sim-topbar-left">
          <button className="life-sim-back" type="button" onClick={() => window.location.assign("/")}>
            {locale === "zh" ? "返回分析页" : "Back"}
          </button>
          <div className="life-sim-meta">
            <div className="life-sim-title">{locale === "zh" ? "群智能体深度推演" : "Deep Multi-Agent Simulation"}</div>
            <div className="life-sim-subtitle">
              {run
                ? `${statusLabel(String(run.status || ""))} · ${Math.round((run.progress ?? 0) * 100)}% · ${run.title || run.run_id}`
                : runId}
              {liveHint ? ` · ${liveHint}` : ""}
              {run?.status === "running" && typeof run.eta_seconds === "number" && run.eta_seconds > 0
                ? ` · ${L("预计剩余", "ETA")} ${fmtDur(run.eta_seconds)}`
                : null}
              {run?.status === "queued" && typeof run.estimated_wait_seconds === "number" && run.estimated_wait_seconds > 0
                ? ` · ${L("预计等待", "Wait")} ${fmtDur(run.estimated_wait_seconds)}`
                : null}
            </div>
            <div className="life-sim-progress">
              <div className="life-sim-progress-bar" style={{ width: `${Math.round((run?.progress ?? 0) * 100)}%` }} />
            </div>
          </div>
        </div>
        <div className="life-sim-topbar-right">
          <div className="life-sim-view">
            <button
              type="button"
              className={viewMode === "graph" ? "life-sim-chip is-active" : "life-sim-chip"}
              onClick={() => setViewMode("graph")}
            >
              {L("图谱", "Graph")}
            </button>
            <button
              type="button"
              className={viewMode === "split" ? "life-sim-chip is-active" : "life-sim-chip"}
              onClick={() => setViewMode("split")}
            >
              {L("拆分", "Split")}
            </button>
            <button
              type="button"
              className={viewMode === "workbench" ? "life-sim-chip is-active" : "life-sim-chip"}
              onClick={() => setViewMode("workbench")}
            >
              {L("工作台", "Workbench")}
            </button>
          </div>
          <button className="life-sim-chip" type="button" onClick={onFlipTheme} aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}>
            {theme === "dark" ? L("日间", "Light") : L("夜间", "Dark")}
          </button>
          <button className="life-sim-chip" type="button" onClick={onFlipLocale} aria-label={locale === "zh" ? "Switch to English" : "切换到中文"}>
            {locale === "zh" ? "EN" : "中文"}
          </button>
          <button className="life-sim-chip" type="button" onClick={() => void stopRun()} disabled={!runId}>
            {locale === "zh" ? "停止" : "Stop"}
          </button>
          <button className="life-sim-chip" type="button" onClick={() => void resumeRun()} disabled={!runId}>
            {locale === "zh" ? "继续" : "Resume"}
          </button>
        </div>
      </div>

      {run?.status === "queued" ? (
        <div className="life-sim-banner">
          <div className="life-sim-banner-title">
            {locale === "zh" ? "排队中" : "Queued"}
          </div>
          <div className="life-sim-banner-body">
            {locale === "zh"
              ? `队列位置：${run.queue_position ?? "-"} / ${run.queue_size ?? "-"}；当前运行：${run.running_run_id ?? "-"}；${run.estimated_wait_seconds ? `预计等待 ${fmtDur(run.estimated_wait_seconds)}` : ""}`
              : `Queue: ${run.queue_position ?? "-"} / ${run.queue_size ?? "-"}; running: ${run.running_run_id ?? "-"}; ${run.estimated_wait_seconds ? `wait ${fmtDur(run.estimated_wait_seconds)}` : ""}`}
          </div>
          {recentRuns.length ? (
            <div className="life-sim-runlist">
              {recentRuns.map((r) => (
                <button
                  key={r.run_id}
                  type="button"
                  className="life-sim-runitem"
                  onClick={() =>
                    window.open(`/life-sim/process/${encodeURIComponent(r.run_id)}`, "_blank", "noopener,noreferrer")
                  }
                >
                  <span className="life-sim-runitem-id">{r.run_id}</span>
                  <span className="life-sim-runitem-meta">
                    {r.status} · {r.step} · {Math.round((r.progress ?? 0) * 100)}%
                  </span>
                </button>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="life-sim-steps">
        {stepTabs.map((s) => (
          <button
            key={s.key}
            type="button"
            className={activeStep === s.key ? "life-sim-step is-active" : "life-sim-step"}
            onClick={() => setActiveStep(s.key)}
          >
            {locale === "zh" ? s.labelZh : s.labelEn}
          </button>
        ))}
      </div>

      <div className="life-sim-body">
        {viewMode === "graph" ? (
          <div className="life-sim-graph">
            <div className="life-sim-panel">
              <div className="life-sim-panel-title">{locale === "zh" ? "图谱" : "Graph"}</div>
              <GraphSvg
                graph={liveGraph ?? graph}
                highlightId={graphHotId || latestEventId}
                highlightEdge={graphHotEdge}
                locale={locale}
              />
            </div>
            <div className="life-sim-panel">
              <div className="life-sim-panel-title">{locale === "zh" ? "动作流" : "Actions"}</div>
              <ActionList actions={actions} endRef={actionsEndRef} />
            </div>
          </div>
        ) : null}

        {viewMode === "workbench" ? (
          <div className="life-sim-workbench">
            <div className="life-sim-panel">
              <div className="life-sim-panel-title">{locale === "zh" ? "动作流（实时）" : "Live actions"}</div>
              <ActionList actions={actions} endRef={actionsEndRef} />
            </div>
            <div className="life-sim-panel">
              <div className="life-sim-panel-title">{locale === "zh" ? "反事实分支" : "Counterfactual"}</div>
              <div className="life-sim-form">
                <input
                  className="life-sim-input"
                  value={cfPoint}
                  onChange={(e) => setCfPoint(e.target.value)}
                  placeholder={locale === "zh" ? "注入点（年龄/阶段/事件ID）" : "Injection point"}
                />
                <textarea
                  className="life-sim-textarea"
                  value={cfText}
                  onChange={(e) => setCfText(e.target.value)}
                  placeholder={locale === "zh" ? "注入变量（想改变的条件/选择）" : "Injection text"}
                />
                <button className="life-sim-primary" type="button" onClick={() => void createBranch()} disabled={cfBusy}>
                  {cfBusy ? (locale === "zh" ? "创建中…" : "Creating…") : (locale === "zh" ? "创建分支" : "Create branch")}
                </button>
              </div>
              {baseId && diff ? (
                <div className="life-sim-diff">
                  <div className="life-sim-diff-title">{locale === "zh" ? "与基线对比" : "Diff vs base"}</div>
                  <div className="report-flow">{String(diff.summary ?? "")}</div>
                </div>
              ) : null}
            </div>
          </div>
        ) : null}

        {viewMode === "split" ? (
          <div className="life-sim-split">
            <div className="life-sim-split-left">
              <div className="life-sim-panel">
                <div className="life-sim-panel-title">{locale === "zh" ? "阶段/年份" : "Timeline"}</div>
                <div className="life-sim-stage-list">
                  {stages.map((s: any, idx: number) => (
                    <button
                      key={idx}
                      type="button"
                      className={idx === selectedStage ? "life-sim-stage is-active" : "life-sim-stage"}
                      onClick={() => setSelectedStage(idx)}
                    >
                      {String(s.title ?? `Stage ${idx + 1}`)}
                    </button>
                  ))}
                </div>
              </div>
              <div className="life-sim-panel">
                <div className="life-sim-panel-title">{locale === "zh" ? "图谱" : "Graph"}</div>
                <GraphSvg
                  graph={liveGraph ?? graph}
                  small
                  highlightId={graphHotId || latestEventId}
                  highlightEdge={graphHotEdge}
                  locale={locale}
                />
              </div>
              <div className="life-sim-panel">
                <div className="life-sim-panel-title">{locale === "zh" ? "动作流（实时）" : "Live actions"}</div>
                <ActionList actions={actions.slice(-40)} endRef={actionsEndRef} />
              </div>
            </div>
            <div className="life-sim-split-right">
              {activeStep === "seed" ? (
                <div className="life-sim-panel">
                  <div className="life-sim-panel-title">{locale === "zh" ? "种子（来自 xgbm 本地测算）" : "Seed"}</div>
                  <div className="report-flow">
                    {locale === "zh"
                      ? "seed 是从 xgbm 的本地结构化测算结果直接携带进入（不包含原分析页的 AI 文案）。"
                      : "Seed is carried from xgbm local structured compute (no AI text)."}
                  </div>
                  <pre className="life-sim-json">
                    {seedObj ? JSON.stringify(seedObj, null, 2) : locale === "zh" ? "加载中…" : "Loading…"}
                  </pre>
                </div>
              ) : null}

              {activeStep === "cast" ? (
                <div className="life-sim-panel">
                  <div className="life-sim-panel-title">{locale === "zh" ? "角色（多流派）" : "Cast"}</div>
                  <div className="report-flow">{locale === "zh" ? `本次参与角色数：${personaList.length}` : `Personas: ${personaList.length}`}</div>
                  <div className="life-sim-cast">
                    {personaList.length ? (
                      personaList.map((p: any, idx: number) => (
                        <div key={p.key ?? idx} className="life-sim-cast-row">
                          <div className="life-sim-cast-name">
                            {String(p.name ?? p.key ?? `persona-${idx + 1}`)}
                          </div>
                          <div className="life-sim-cast-meta">
                            {String(p.school ?? "")}
                            {p.methodology ? ` · ${String(p.methodology)}` : ""}
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="report-flow">{locale === "zh" ? "加载中…" : "Loading…"}</div>
                    )}
                  </div>
                </div>
              ) : null}

              {activeStep === "simulation" ? (
                <div className="life-sim-panel">
                  <div className="life-sim-panel-title">{locale === "zh" ? "推演（阶段摘要）" : "Simulation"}</div>
                  <div className="life-sim-stage-detail">
                    <div className="life-sim-stage-detail-title">{stageDetail.title}</div>
                    <div className="report-flow">{stageDetail.moderator || (locale === "zh" ? "等待该阶段产出…" : "Waiting…" )}</div>
                    {stageRounds.length ? (
                      <div className="life-sim-rounds">
                        {stageRounds.map((rr: any) => (
                          <div key={rr.round_index} className="life-sim-round">
                            <div className="life-sim-round-head">
                              {locale === "zh" ? `回合 ${Number(rr.round_index) + 1}` : `Round ${Number(rr.round_index) + 1}`}
                              {rr.adopted_event ? ` · ${String(rr.adopted_event)}` : ""}
                            </div>
                            {rr.core_risk ? <div className="report-flow">{locale === "zh" ? `核心风险：${rr.core_risk}` : `Risk: ${rr.core_risk}`}</div> : null}
                            {rr.key_opportunity ? (
                              <div className="report-flow">
                                {locale === "zh" ? `关键机会：${rr.key_opportunity}` : `Opportunity: ${rr.key_opportunity}`}
                              </div>
                            ) : null}
                            {rr.evidence ? <div className="report-flow">{locale === "zh" ? `证据链：${rr.evidence}` : `Evidence: ${rr.evidence}`}</div> : null}
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                </div>
              ) : null}

              {activeStep === "report" ? (
                <div className="life-sim-panel">
                  <div className="life-sim-panel-title">{locale === "zh" ? "报告（总报告）" : "Report"}</div>
                  <div className="report-flow">{report || (locale === "zh" ? "等待生成…" : "Generating…")}</div>
                </div>
              ) : null}

              {activeStep === "interaction" ? (
                <div className="life-sim-panel">
                  <div className="life-sim-panel-title">{locale === "zh" ? "追问（互动）" : "Interaction"}</div>
                  <div className="life-sim-chat">
                    <div className="life-sim-chat-log">
                      {chatLog.map((m, idx) => (
                        <div key={idx} className={m.role === "user" ? "life-sim-chat-row user" : "life-sim-chat-row"}>
                          <div className="life-sim-chat-bubble report-flow">{m.content}</div>
                        </div>
                      ))}
                    </div>
                    <div className="life-sim-chat-compose">
                      <input
                        className="life-sim-input"
                        value={chatInput}
                        onChange={(e) => setChatInput(e.target.value)}
                        placeholder={locale === "zh" ? "继续追问..." : "Ask..." }
                        disabled={chatBusy}
                      />
                      <button className="life-sim-primary" type="button" onClick={() => void sendChat()} disabled={chatBusy || !chatInput.trim()}>
                        {locale === "zh" ? "发送" : "Send"}
                      </button>
                    </div>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}

function GraphSvg(props: {
  graph: any;
  small?: boolean;
  highlightId?: string;
  highlightEdge?: { source: string; target: string } | null;
  locale: Locale;
}) {
  const { graph, small, highlightId, highlightEdge, locale } = props;
  const nodes = Array.isArray(graph?.nodes) ? graph.nodes : [];
  const edges = Array.isArray(graph?.edges) ? graph.edges : [];
  const coords = graph?.coords ?? {};
  const w = small ? 320 : 520;
  const h = small ? 320 : 520;
  const interactive = !small;

  const [scale, setScale] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [showAllLabels, setShowAllLabels] = useState(true);
  const [hoverId, setHoverId] = useState<string>("");
  const fitRef = useRef<string>("");
  const dragRef = useRef<{ active: boolean; sx: number; sy: number; px: number; py: number }>({
    active: false,
    sx: 0,
    sy: 0,
    px: 0,
    py: 0,
  });
  const svgRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!interactive) return;
    setScale(1);
    setPan({ x: 0, y: 0 });
    setShowAllLabels(true);
    setHoverId("");
  }, [interactive, graph?.nodes?.length]);

  const colorOf = (n: any) => {
    const c = typeof n?.color === "string" ? String(n.color) : "";
    if (c) return c;
    const g = String(n?.group || "");
    if (g === "core") return "rgba(255,255,255,0.75)";
    if (g === "persona") return "rgba(203,213,225,0.70)";
    if (g === "domain") return "rgba(139,92,246,0.62)";
    if (g === "trait") return "rgba(165,180,252,0.64)";
    if (g === "stage") return "rgba(148,163,184,0.68)";
    if (g === "event") return "rgba(139,92,246,0.58)";
    if (g === "xgbm") return "rgba(125,211,252,0.60)";
    return "rgba(255,255,255,0.50)";
  };

  const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

  useEffect(() => {
    if (!interactive) return;
    const fitKey = String(graph?.__fit_id ?? "");
    if (!fitKey) return;
    if (fitRef.current === fitKey) return;
    fitRef.current = fitKey;
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    for (const n of nodes) {
      const c = coords?.[n.id];
      if (!c) continue;
      minX = Math.min(minX, Number(c.x));
      minY = Math.min(minY, Number(c.y));
      maxX = Math.max(maxX, Number(c.x));
      maxY = Math.max(maxY, Number(c.y));
    }
    if (!Number.isFinite(minX) || !Number.isFinite(minY) || !Number.isFinite(maxX) || !Number.isFinite(maxY)) return;
    const pad = 56;
    const contentW = Math.max(1, maxX - minX + pad * 2);
    const contentH = Math.max(1, maxY - minY + pad * 2);
    const s = clamp(Math.min(w / contentW, h / contentH), 0.35, 2.6);
    const left = (w - contentW * s) / 2;
    const top = (h - contentH * s) / 2;
    setScale(s);
    setPan({ x: left - (minX - pad) * s, y: top - (minY - pad) * s });
  }, [interactive, graph, nodes.length]);

  const applyWheelZoom = (clientX: number, clientY: number, deltaY: number) => {
    const next = clamp(scale * (deltaY > 0 ? 0.92 : 1.08), 0.35, 3.2);
    const rect = svgRef.current?.getBoundingClientRect();
    if (!rect) {
      setScale(next);
      return;
    }
    const mx = clientX - rect.left;
    const my = clientY - rect.top;
    const wx = (mx - pan.x) / scale;
    const wy = (my - pan.y) / scale;
    const nx = mx - wx * next;
    const ny = my - wy * next;
    setScale(next);
    setPan({ x: nx, y: ny });
  };

  useEffect(() => {
    if (!interactive) return;
    const el = svgRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      applyWheelZoom(e.clientX, e.clientY, e.deltaY);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      el.removeEventListener("wheel", onWheel as any);
    };
  }, [interactive, scale, pan.x, pan.y]);

  const onPointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!interactive) return;
    if (e.button !== 0) return;
    (e.currentTarget as any).setPointerCapture?.(e.pointerId);
    dragRef.current = { active: true, sx: e.clientX, sy: e.clientY, px: pan.x, py: pan.y };
  };

  const onPointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!interactive) return;
    if (!dragRef.current.active) return;
    const dx = e.clientX - dragRef.current.sx;
    const dy = e.clientY - dragRef.current.sy;
    setPan({ x: dragRef.current.px + dx, y: dragRef.current.py + dy });
  };

  const onPointerUp = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!interactive) return;
    dragRef.current.active = false;
    (e.currentTarget as any).releasePointerCapture?.(e.pointerId);
  };

  const resetView = () => {
    setScale(1);
    setPan({ x: 0, y: 0 });
  };

  const shouldShowLabel = (n: any, hot: boolean) => {
    if (small) return false;
    if (hot) return true;
    if (hoverId && String(n?.id ?? "") === hoverId) return true;
    const g = String(n?.group ?? "");
    if (g === "core" || g === "stage") return true;
    if (showAllLabels) return true;
    if (scale >= 1.55) return true;
    return false;
  };

  return (
    <div className={interactive ? "life-sim-graph-wrap is-interactive" : "life-sim-graph-wrap"}>
      {interactive ? (
        <>
          <div className="life-sim-graph-legend">
            {(() => {
              const personaTotal = typeof graph?.__persona_total === "number" ? Number(graph.__persona_total) : null;
              const personaShown = typeof graph?.__persona_shown === "number" ? Number(graph.__persona_shown) : null;
              const personaN = nodes.filter((n: any) => String(n?.id ?? "").startsWith("persona:")).length;
              const stageN = nodes.filter((n: any) => String(n?.id ?? "").startsWith("stage:")).length;
              const eventN = nodes.filter((n: any) => {
                const id = String(n?.id ?? "");
                return id.startsWith("event:") || id.startsWith("act:") || id.startsWith("error:");
              }).length;
              const pText =
                personaTotal != null && personaShown != null && personaTotal > personaShown
                  ? `${personaShown}/${personaTotal}`
                  : `${personaN}`;
              return (
                <div className="life-sim-graph-legend-pill">
                  {locale === "zh"
                    ? `角色 ${pText} · 阶段 ${stageN} · 事件 ${eventN}`
                    : `Personas ${pText} · Stages ${stageN} · Events ${eventN}`}
                </div>
              );
            })()}
          </div>
          <div className="life-sim-graph-controls">
            <button className="life-sim-graph-btn" type="button" onClick={() => setScale((v) => clamp(v * 1.15, 0.35, 3.2))}>
              +
            </button>
            <button className="life-sim-graph-btn" type="button" onClick={() => setScale((v) => clamp(v / 1.15, 0.35, 3.2))}>
              −
            </button>
            <button className="life-sim-graph-btn" type="button" onClick={() => setShowAllLabels((v) => !v)}>
              {locale === "zh" ? (showAllLabels ? "收起标签" : "展开标签") : showAllLabels ? "Less labels" : "More labels"}
            </button>
            <button className="life-sim-graph-btn" type="button" onClick={resetView}>
              {locale === "zh" ? "复位" : "Reset"}
            </button>
          </div>
        </>
      ) : null}
      <svg
        ref={svgRef}
        width={interactive ? "100%" : w}
        height={interactive ? "100%" : h}
        viewBox={`0 0 ${w} ${h}`}
        className={interactive ? "life-sim-graph-svg is-interactive" : "life-sim-graph-svg"}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        <g transform={`translate(${pan.x} ${pan.y}) scale(${scale})`}>
          {edges.map((e: any, idx: number) => {
            const a = coords?.[e.source] ?? null;
            const b = coords?.[e.target] ?? null;
            if (!a || !b) return null;
            const he = highlightEdge
              ? (String(highlightEdge.source) === String(e.source) && String(highlightEdge.target) === String(e.target)) ||
                (String(highlightEdge.source) === String(e.target) && String(highlightEdge.target) === String(e.source))
              : false;
            const kind = String(e?.kind ?? "");
            const baseOpacity =
              kind === "persona" ? 0.10 : kind === "seed" ? 0.20 : kind === "stage" ? 0.20 : kind === "event" ? 0.18 : 0.18;
            const stroke = typeof e?.color === "string" ? String(e.color) : "currentColor";
            return (
              <line
                key={idx}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke={stroke}
                strokeOpacity={he ? undefined : baseOpacity}
                strokeWidth={he ? 2.6 : 1}
                className={he ? "life-sim-graph-edge is-hot" : "life-sim-graph-edge"}
              />
            );
          })}
          {nodes.map((n: any) => {
            const c = coords?.[n.id] ?? { x: w / 2, y: h / 2 };
            const label = String(n.label ?? n.id);
            const fill = colorOf(n);
            const hot = highlightId && String(n.id) === String(highlightId);
            const showLabel = shouldShowLabel(n, Boolean(hot));
            return (
              <g
                key={n.id}
                className={hot ? "life-sim-graph-node is-hot" : "life-sim-graph-node"}
                transform={`translate(${c.x} ${c.y})`}
                onPointerEnter={() => setHoverId(String(n.id))}
                onPointerLeave={() => setHoverId("")}
              >
                <circle r={small ? 4 : 6} fill={fill} stroke="rgba(255,255,255,0.12)" strokeWidth={1}>
                  <title>{`${label}${n.group ? ` (${String(n.group)})` : ""}`}</title>
                </circle>
                {showLabel ? (
                  <text x={8} y={4} fontSize={11} fill={fill} fillOpacity={0.92}>
                    {label}
                  </text>
                ) : null}
              </g>
            );
          })}
        </g>
      </svg>
    </div>
  );
}

function ActionList(props: { actions: any[]; endRef: RefObject<HTMLDivElement> }) {
  const { actions, endRef } = props;
  return (
    <div className="life-sim-actions">
      {actions.map((a, idx) => (
        <div key={idx} className="life-sim-action">
          <div className="life-sim-action-meta">
            {typeof a._seq === "number" ? `#${a._seq} · ` : ""}
            {String(a.type ?? "")}
            {typeof a.stage_index === "number" ? ` · stage ${a.stage_index + 1}` : ""}
            {typeof a.round_index === "number" ? ` · round ${a.round_index + 1}` : ""}
            {a.persona_name ? ` · ${String(a.persona_name)}` : ""}
          </div>
          {a.text ? <div className="report-flow">{String(a.text)}</div> : null}
        </div>
      ))}
      <div ref={endRef} />
    </div>
  );
}
