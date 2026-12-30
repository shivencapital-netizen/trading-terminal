import { useState, useEffect } from "react";

const API_BASE = process.env.REACT_APP_API_BASE || "http://127.0.0.1:8000";

const parseJsonResponse = async (res) => {
  const text = await res.text();
  if (!text) return {};
  try {
    return JSON.parse(text);
  } catch (err) {
    return { detail: text };
  }
};

export default function DataLoader() {
  const [activeTab, setActiveTab] = useState("load");
  const [incrementalScope, setIncrementalScope] = useState("one");
  const [incrementalSymbol, setIncrementalSymbol] = useState("");
  const [backfillYears, setBackfillYears] = useState(7);
  const [fullScope, setFullScope] = useState("single");
  const [fullSymbol, setFullSymbol] = useState("");
  const [fullYears, setFullYears] = useState(1);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [symbolStatus, setSymbolStatus] = useState([]);
  const [latestLiveCandles, setLatestLiveCandles] = useState([]);
  const [deleteMode, setDeleteMode] = useState("symbol-year");
  const [deleteSymbol, setDeleteSymbol] = useState("");
  const [deleteYear, setDeleteYear] = useState(new Date().getFullYear());
  const [deleteBeforeDate, setDeleteBeforeDate] = useState("");
  const [refreshSymbol, setRefreshSymbol] = useState("");
  const [instrumentSymbol, setInstrumentSymbol] = useState("");
  const [instruments, setInstruments] = useState([]);
  const [incrementalJob, setIncrementalJob] = useState({
    running: false,
    phase: "idle",
    completed: 0,
    total: 0,
    inserted: 0,
    current_symbol: null,
    error: null,
  });

  const runIncremental = async (e) => {
    e.preventDefault();

    if (incrementalScope === "one" && !incrementalSymbol.trim()) {
      setMessage("❌ Please enter a symbol for incremental update");
      return;
    }

    setLoading(true);
    setMessage("⏳ Running incremental update...");

    try {
      let url = `${API_BASE}/api/v1/admin/load-history-1m-delta`;
      if (incrementalScope === "one") {
        url += `?symbol=${incrementalSymbol.toUpperCase()}`;
      } else if (incrementalScope === "never") {
        url += "?mode=never";
      } else if (incrementalScope === "backfill-missing") {
        url += `?mode=backfill-missing&years=${backfillYears}`;
      }

      const res = await fetch(url, { method: "POST" });
      const data = await parseJsonResponse(res);

      if (res.ok) {
        if (data.started) {
          setIncrementalJob({
            running: true,
            phase: "running",
            completed: 0,
            total: data.symbol_count || 0,
            inserted: 0,
            current_symbol: null,
            error: null,
          });
          setMessage(`⏳ Incremental update started for ${data.symbol_count || 0} symbols. Processing in the background...`);
        } else if (incrementalScope === "never") {
          setMessage(`✅ Loaded ${data.inserted} candles for ${data.symbol_count || 0} never-loaded symbols`);
          setLoading(false);
        } else if (incrementalScope === "backfill-missing") {
          setMessage(`✅ Backfilled missing candles: ${data.inserted} rows across ${data.symbol_count || 0} symbols (${backfillYears} years window)`);
          setLoading(false);
        } else {
          setLoading(false);
          setMessage(`✅ Incremental loaded ${data.inserted} candles for ${data.symbol}`);
        }
        setIncrementalSymbol("");
        fetchSymbolStatus();
      } else {
        setMessage(`❌ Error: ${data.detail || "Failed to load data"}`);
      }
    } catch (err) {
      console.error("Incremental load error:", err);
      setMessage(`❌ Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const runFullLoad = async (e) => {
    e.preventDefault();

    if (fullScope === "single" && !fullSymbol.trim()) {
      setMessage("❌ Please enter a symbol for full load");
      return;
    }

    setLoading(true);
    setMessage("⏳ Running full load...");

    try {
      let url = `${API_BASE}/api/v1/admin/load-history-1m`;
      if (fullScope === "single") {
        url += `?symbol=${fullSymbol.toUpperCase()}&years=${fullYears}`;
      } else if (fullScope === "all-one-year") {
        url += `?years=1`;
      } else {
        url += `?years=${fullYears}`;
      }

      const res = await fetch(url, { method: "POST" });
      const data = await parseJsonResponse(res);

      if (res.ok) {
        const displayTarget = data.symbol === "ALL" ? "all symbols" : data.symbol;
        setMessage(`✅ Full load inserted ${data.inserted} candles for ${displayTarget}`);
        setFullSymbol("");
        fetchSymbolStatus();
      } else {
        setMessage(`❌ Error: ${data.detail || "Failed to load data"}`);
      }
    } catch (err) {
      console.error("Full load error:", err);
      setMessage(`❌ Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const fetchSymbolStatus = async () => {
    
    try {
      const res = await fetch(`${API_BASE}/api/v1/admin/symbol-status`);
      if (res.ok) {
        const data = await parseJsonResponse(res);
        setSymbolStatus(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      console.error("Status fetch error:", err);
    }
  };

  const fetchLatestLiveCandles = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/v1/admin/latest-live-candles?limit=600`);
      if (res.ok) {
        const data = await parseJsonResponse(res);
        setLatestLiveCandles(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      console.error("Latest live candles fetch error:", err);
    }
  };

  const refreshStatusViews = async () => {
    await Promise.all([fetchSymbolStatus(), fetchLatestLiveCandles()]);
  };

  const fetchInstruments = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/v1/admin/instruments`);
      const data = await parseJsonResponse(res);
      if (!res.ok) {
        throw new Error(data.detail || "Failed to load instruments");
      }
      setInstruments(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error("Instrument list error:", err);
      setMessage(`❌ Error: ${err.message}`);
    }
  };

  const addInstrument = async (e) => {
    e.preventDefault();
    const symbol = instrumentSymbol.trim().toUpperCase();
    if (!symbol) {
      setMessage("❌ Please enter a symbol");
      return;
    }

    setLoading(true);
    setMessage("⏳ Adding instrument...");
    try {
      const res = await fetch(
        `${API_BASE}/api/v1/admin/instruments?symbol=${encodeURIComponent(symbol)}`,
        { method: "POST" }
      );
      const data = await parseJsonResponse(res);
      if (!res.ok) {
        setMessage(`❌ Error: ${data.detail || "Failed to add instrument"}`);
        return;
      }

      setInstrumentSymbol("");
      setMessage(`✅ Added ${data.symbol} to the instrument list`);
      await fetchInstruments();
      await fetchSymbolStatus();
    } catch (err) {
      console.error("Add instrument error:", err);
      setMessage(`❌ Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const removeInstrument = async (symbol) => {
    const confirmed = window.confirm(
      `Remove ${symbol} from the instrument list? Its historical candle data will be kept.`
    );
    if (!confirmed) return;

    setLoading(true);
    setMessage(`⏳ Removing ${symbol}...`);
    try {
      const res = await fetch(
        `${API_BASE}/api/v1/admin/instruments/${encodeURIComponent(symbol)}`,
        { method: "DELETE" }
      );
      const data = await parseJsonResponse(res);
      if (!res.ok) {
        setMessage(`❌ Error: ${data.detail || "Failed to remove instrument"}`);
        return;
      }

      setMessage(`✅ Removed ${symbol} from the instrument list`);
      await fetchInstruments();
      await fetchSymbolStatus();
    } catch (err) {
      console.error("Remove instrument error:", err);
      setMessage(`❌ Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const refreshLiveToday = async (e) => {
    e.preventDefault();

    setLoading(true);
    setMessage("⏳ Refreshing today's live data...");

    try {
      let url = `${API_BASE}/api/v1/admin/refresh-live-today`;
      if (refreshSymbol.trim()) {
        url += `?symbol=${refreshSymbol.toUpperCase()}`;
      }

      const res = await fetch(url, { method: "POST" });
      const data = await parseJsonResponse(res);

      if (res.ok) {
        const target = refreshSymbol.trim() ? refreshSymbol.toUpperCase() : "all symbols";
        setMessage(`✅ Refreshed today data for ${target}: ${data.inserted} candles inserted.`);
        setRefreshSymbol("");
        fetchSymbolStatus();
      } else {
        setMessage(`❌ Error: ${data.detail || "Failed to refresh live data"}`);
      }
    } catch (err) {
      console.error("Refresh live data error:", err);
      setMessage(`❌ Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const neverLoadedCount = symbolStatus.reduce((count, item) => {
    const lastLoaded = item.last_loaded_time;
    const isNeverLoaded =
      lastLoaded === null ||
      lastLoaded === undefined ||
      lastLoaded === "" ||
      lastLoaded === "Never";
    return count + (isNeverLoaded ? 1 : 0);
  }, 0);

  const deleteData = async (e) => {
    e.preventDefault();

    if (deleteMode === "symbol-year" && !deleteSymbol.trim()) {
      setMessage("❌ Please enter a symbol");
      return;
    }

    if (deleteMode === "before-date" && !deleteBeforeDate) {
      setMessage("❌ Please select a date");
      return;
    }

    const confirmed = window.confirm(
      `⚠️ Are you sure you want to delete? This cannot be undone!\n\nMode: ${
        deleteMode === "all" ? "All symbols" :
        deleteMode === "all-years" ? "All years for one symbol" :
        deleteMode === "current-year" ? "Current year data" :
        deleteMode === "before-date" ? `All symbols' data before ${deleteBeforeDate}` :
        "One symbol, one year"
      }`
    );

    if (!confirmed) return;

    setLoading(true);
    setMessage("⏳ Deleting...");

    try {
      let url = `${API_BASE}/api/v1/admin/delete-history-1m`;

      if (deleteMode === "all") {
        url += "?mode=all";
      } else if (deleteMode === "all-years") {
        url += `?mode=all-years&symbol=${deleteSymbol.toUpperCase()}`;
      } else if (deleteMode === "current-year") {
        url += `?mode=current-year`;
      } else if (deleteMode === "symbol-year") {
        url += `?mode=symbol-year&symbol=${deleteSymbol.toUpperCase()}&year=${deleteYear}`;
      } else if (deleteMode === "before-date") {
        url += `?mode=before-date&before_date=${deleteBeforeDate}`;
      }

      const res = await fetch(url, { method: "POST" });
      const data = await parseJsonResponse(res);

      if (res.ok) {
        setMessage(`✅ Deleted ${data.deleted || 0} candles successfully`);
        setDeleteSymbol("");
        setDeleteBeforeDate("");
        fetchSymbolStatus();
      } else {
        setMessage(`❌ Error: ${data.detail || "Failed to delete data"}`);
      }
    } catch (err) {
      console.error("Delete error:", err);
      setMessage(`❌ Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const fetchIncrementalJobStatus = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/v1/admin/incremental-load-status`);
      if (!res.ok) return;
      const data = await parseJsonResponse(res);
      setIncrementalJob(data);

      if (data.phase === "completed") {
        setLoading(false);
        setMessage(data.error
          ? `⚠️ Incremental update completed with warnings: ${data.inserted} new candles across ${data.completed}/${data.total} symbols. ${data.error}`
          : `✅ Incremental update completed: ${data.inserted} new candles across ${data.completed}/${data.total} symbols`);
        await fetchSymbolStatus();
      } else if (data.phase === "failed") {
        setLoading(false);
        setMessage(`❌ Incremental update failed: ${data.error || "Unknown error"}`);
      }
    } catch (err) {
      console.error("Incremental status fetch error:", err);
    }
  };

  // Fetch status on mount
  useEffect(() => {
    refreshStatusViews();
  }, []);

  useEffect(() => {
    fetchIncrementalJobStatus();
  }, []);

  useEffect(() => {
    if (!incrementalJob.running) return undefined;
    const intervalId = window.setInterval(fetchIncrementalJobStatus, 3000);
    return () => window.clearInterval(intervalId);
  }, [incrementalJob.running]);

  return (
    <div style={{ padding: "20px", maxWidth: "1200px" }}>
      <h1>📊 Historical Data Loader</h1>

      {/* Tabs */}
      <div style={{ marginBottom: "20px", borderBottom: "2px solid #ddd" }}>
        <button
          onClick={() => setActiveTab("load")}
          style={{
            padding: "10px 20px",
            marginRight: "10px",
            background: activeTab === "load" ? "#007bff" : "#f0f0f0",
            color: activeTab === "load" ? "white" : "black",
            border: "none",
            borderRadius: "4px 4px 0 0",
            cursor: "pointer",
            fontWeight: "bold",
          }}
        >
          Load Data
        </button>
        <button
          onClick={() => setActiveTab("status")}
          style={{
            padding: "10px 20px",
            marginRight: "10px",
            background: activeTab === "status" ? "#007bff" : "#f0f0f0",
            color: activeTab === "status" ? "white" : "black",
            border: "none",
            borderRadius: "4px 4px 0 0",
            cursor: "pointer",
            fontWeight: "bold",
          }}
        >
          Load Status
        </button>
        <button
          onClick={() => {
            setActiveTab("instruments");
            fetchInstruments();
          }}
          style={{
            padding: "10px 20px",
            marginRight: "10px",
            background: activeTab === "instruments" ? "#007bff" : "#f0f0f0",
            color: activeTab === "instruments" ? "white" : "black",
            border: "none",
            borderRadius: "4px 4px 0 0",
            cursor: "pointer",
            fontWeight: "bold",
          }}
        >
          Manage Instruments
        </button>
        <button
          onClick={() => setActiveTab("delete")}
          style={{
            padding: "10px 20px",
            background: activeTab === "delete" ? "#dc3545" : "#f0f0f0",
            color: activeTab === "delete" ? "white" : "black",
            border: "none",
            borderRadius: "4px 4px 0 0",
            cursor: "pointer",
            fontWeight: "bold",
          }}
        >
          Delete Data
        </button>
        <button
          onClick={() => setActiveTab("live-extract")}
          style={{
            padding: "10px 20px",
            marginLeft: "10px",
            background: activeTab === "live-extract" ? "#20c997" : "#f0f0f0",
            color: activeTab === "live-extract" ? "white" : "black",
            border: "none",
            borderRadius: "4px 4px 0 0",
            cursor: "pointer",
            fontWeight: "bold",
          }}
        >
          Live Extract
        </button>
      </div>

      {/* Load Data Tab */}
      {activeTab === "load" && (
        <div style={{ padding: "20px", background: "#f9f9f9", borderRadius: "4px" }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <h2>Load 1-Minute Historical Data</h2>
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '8px',
                padding: '8px 12px',
                background: '#f0f9ff',
                border: '1px solid #b6e0fe',
                borderRadius: '999px',
                color: '#055160',
                fontWeight: 'bold',
              }}
            >
              <span>Never loaded:</span>
              <span
                style={{
                  minWidth: '32px',
                  textAlign: 'center',
                  background: '#e0f2fe',
                  borderRadius: '999px',
                  padding: '4px 10px',
                }}
              >
                {neverLoadedCount}
              </span>
            </div>
          </div>
          <form onSubmit={runIncremental} style={{ display: "flex", flexDirection: "column", gap: "15px" }}>
            <div>
              <label style={{ display: "block", marginBottom: "10px", fontWeight: "bold" }}>
                Incremental Mode
              </label>
              <div style={{ display: "flex", gap: "15px", flexWrap: "wrap" }}>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="one"
                    checked={incrementalScope === "one"}
                    onChange={(e) => setIncrementalScope(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  One symbol incremental
                </label>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="all"
                    checked={incrementalScope === "all"}
                    onChange={(e) => setIncrementalScope(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  All symbols incremental
                </label>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="never"
                    checked={incrementalScope === "never"}
                    onChange={(e) => setIncrementalScope(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  Never-loaded symbols only
                </label>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="backfill-missing"
                    checked={incrementalScope === "backfill-missing"}
                    onChange={(e) => setIncrementalScope(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  Backfill missing history (all symbols)
                </label>
              </div>
            </div>

            {incrementalScope === "backfill-missing" && (
              <div>
                <label style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                  Years window
                </label>
                <input
                  type="number"
                  value={backfillYears}
                  onChange={(e) => setBackfillYears(Math.max(1, parseInt(e.target.value) || 1))}
                  min="1"
                  max="15"
                  style={{
                    padding: "8px",
                    border: "1px solid #ccc",
                    borderRadius: "4px",
                    width: "100px",
                  }}
                />
              </div>
            )}

            {incrementalScope === "one" && (
              <div>
                <label style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                  Symbol
                </label>
                <input
                  type="text"
                  value={incrementalSymbol}
                  onChange={(e) => setIncrementalSymbol(e.target.value.toUpperCase())}
                  placeholder="e.g., AAPL"
                  style={{
                    padding: "8px",
                    border: "1px solid #ccc",
                    borderRadius: "4px",
                    width: "150px",
                  }}
                />
              </div>
            )}

            <div style={{ display: "flex", alignItems: "flex-end" }}>
              <button
                type="submit"
                disabled={loading}
                style={{
                  padding: "8px 20px",
                  background: loading ? "#ccc" : "#28a745",
                  color: "white",
                  border: "none",
                  borderRadius: "4px",
                  cursor: loading ? "not-allowed" : "pointer",
                  fontWeight: "bold",
                }}
              >
                {loading ? "Running..." : "Run Incremental Update"}
              </button>
            </div>
          </form>

          {incrementalJob.running && (
            <div style={{ marginTop: "15px", padding: "12px", background: "#e9f2ff", borderRadius: "6px", border: "1px solid #b6d4fe" }}>
              <div style={{ fontWeight: "bold", marginBottom: "6px" }}>
                Processing {incrementalJob.current_symbol || "symbols"}: {incrementalJob.completed}/{incrementalJob.total}
              </div>
              <div style={{ height: "8px", background: "#d0d7de", borderRadius: "999px", overflow: "hidden" }}>
                <div
                  style={{
                    height: "100%",
                    width: `${incrementalJob.total ? Math.round((incrementalJob.completed / incrementalJob.total) * 100) : 0}%`,
                    background: "#28a745",
                    transition: "width 150ms ease",
                  }}
                />
              </div>
              <div style={{ marginTop: "6px", fontSize: "12px", color: "#555" }}>
                {incrementalJob.inserted} new candles inserted
              </div>
            </div>
          )}

          <div style={{ height: "1px", background: "#ddd", margin: "30px 0" }} />

          <div>
            <h3>Refresh Live Today</h3>
            <form onSubmit={refreshLiveToday} style={{ display: "flex", flexDirection: "column", gap: "15px" }}>
              <div>
                <label style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                  Symbol (leave blank to refresh all symbols)
                </label>
                <input
                  type="text"
                  value={refreshSymbol}
                  onChange={(e) => setRefreshSymbol(e.target.value.toUpperCase())}
                  placeholder="e.g., AAPL"
                  style={{
                    padding: "8px",
                    border: "1px solid #ccc",
                    borderRadius: "4px",
                    width: "150px",
                  }}
                />
              </div>

              <div style={{ display: "flex", alignItems: "flex-end" }}>
                <button
                  type="submit"
                  disabled={loading}
                  style={{
                    padding: "8px 20px",
                    background: loading ? "#ccc" : "#17a2b8",
                    color: "white",
                    border: "none",
                    borderRadius: "4px",
                    cursor: loading ? "not-allowed" : "pointer",
                    fontWeight: "bold",
                  }}
                >
                  {loading ? "Refreshing..." : "Refresh Live Today"}
                </button>
              </div>
            </form>
          </div>

          <div style={{ height: "1px", background: "#ddd", margin: "30px 0" }} />

          <div>
            <h3>Full Load</h3>
            <form onSubmit={runFullLoad} style={{ display: "flex", flexDirection: "column", gap: "15px" }}>
              <div>
                <label style={{ display: "block", marginBottom: "10px", fontWeight: "bold" }}>
                  Full Load Mode
                </label>
                <div style={{ display: "flex", gap: "15px", flexWrap: "wrap" }}>
                  <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                    <input
                      type="radio"
                      value="single"
                      checked={fullScope === "single"}
                      onChange={(e) => setFullScope(e.target.value)}
                      style={{ marginRight: "5px" }}
                    />
                    Single symbol full load
                  </label>
                  <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                    <input
                      type="radio"
                      value="all-one-year"
                      checked={fullScope === "all-one-year"}
                      onChange={(e) => setFullScope(e.target.value)}
                      style={{ marginRight: "5px" }}
                    />
                    All symbols, 1 year
                  </label>
                  <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                    <input
                      type="radio"
                      value="all-all-years"
                      checked={fullScope === "all-all-years"}
                      onChange={(e) => setFullScope(e.target.value)}
                      style={{ marginRight: "5px" }}
                    />
                    All symbols, N years
                  </label>
                </div>
              </div>

              {fullScope === "single" && (
                <div>
                  <label style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                    Symbol
                  </label>
                  <input
                    type="text"
                    value={fullSymbol}
                    onChange={(e) => setFullSymbol(e.target.value.toUpperCase())}
                    placeholder="e.g., AAPL"
                    style={{
                      padding: "8px",
                      border: "1px solid #ccc",
                      borderRadius: "4px",
                      width: "150px",
                    }}
                  />
                </div>
              )}

              {(fullScope === "single" || fullScope === "all-all-years") && (
                <div>
                  <label style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                    Years to Load
                  </label>
                  <input
                    type="number"
                    value={fullYears}
                    onChange={(e) => setFullYears(Math.max(1, parseInt(e.target.value) || 1))}
                    min="1"
                    style={{
                      padding: "8px",
                      border: "1px solid #ccc",
                      borderRadius: "4px",
                      width: "100px",
                    }}
                  />
                </div>
              )}

              <div style={{ display: "flex", alignItems: "flex-end" }}>
                <button
                  type="submit"
                  disabled={loading}
                  style={{
                    padding: "8px 20px",
                    background: loading ? "#ccc" : "#007bff",
                    color: "white",
                    border: "none",
                    borderRadius: "4px",
                    cursor: loading ? "not-allowed" : "pointer",
                    fontWeight: "bold",
                  }}
                >
                  {loading ? "Running..." : "Run Full Load"}
                </button>
              </div>
            </form>
          </div>

          {message && (
            <div
              style={{
                marginTop: "15px",
                padding: "10px",
                background: message.includes("✅") ? "#d4edda" : "#f8d7da",
                color: message.includes("✅") ? "#155724" : "#721c24",
                border: "1px solid",
                borderRadius: "4px",
              }}
            >
              {message}
            </div>
          )}
        </div>
      )}

      {activeTab === "instruments" && (
        <div style={{ padding: "20px", background: "#f9f9f9", borderRadius: "4px" }}>
          <h2>Manage Instruments</h2>
          <p>Add symbols to or remove them from the backend instrument list. Removing a symbol keeps its historical candle data.</p>

          <form onSubmit={addInstrument} style={{ display: "flex", alignItems: "flex-end", gap: "10px", flexWrap: "wrap" }}>
            <div>
              <label htmlFor="new-instrument-symbol" style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                Symbol
              </label>
              <input
                id="new-instrument-symbol"
                type="text"
                value={instrumentSymbol}
                onChange={(e) => setInstrumentSymbol(e.target.value.toUpperCase())}
                placeholder="e.g., AAPL"
                maxLength={15}
                required
                style={{
                  padding: "8px",
                  border: "1px solid #ccc",
                  borderRadius: "4px",
                  width: "150px",
                }}
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              style={{
                padding: "9px 18px",
                background: loading ? "#999" : "#28a745",
                color: "white",
                border: "none",
                borderRadius: "4px",
                cursor: loading ? "not-allowed" : "pointer",
                fontWeight: "bold",
              }}
            >
              {loading ? "Working..." : "Add Symbol"}
            </button>
            <button
              type="button"
              onClick={fetchInstruments}
              disabled={loading}
              style={{
                padding: "9px 18px",
                background: "#6c757d",
                color: "white",
                border: "none",
                borderRadius: "4px",
                cursor: loading ? "not-allowed" : "pointer",
              }}
            >
              Refresh List
            </button>
          </form>

          {message && (
            <div
              role="status"
              style={{
                marginTop: "15px",
                padding: "10px",
                background: message.includes("✅") ? "#d4edda" : message.includes("⏳") ? "#e2e3e5" : "#f8d7da",
                color: message.includes("✅") ? "#155724" : "#721c24",
                border: "1px solid",
                borderRadius: "4px",
              }}
            >
              {message}
            </div>
          )}

          <h3 style={{ marginTop: "25px" }}>Instrument List ({instruments.length})</h3>
          {instruments.length === 0 ? (
            <p>No instruments found. Add a symbol above.</p>
          ) : (
            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", background: "white" }}>
                <thead>
                  <tr>
                    {["Symbol", "Name", "Exchange", "Action"].map((heading) => (
                      <th
                        key={heading}
                        style={{ padding: "10px", borderBottom: "2px solid #ddd", textAlign: "left" }}
                      >
                        {heading}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {instruments.map((instrument) => (
                    <tr key={instrument.symbol}>
                      <td style={{ padding: "10px", borderBottom: "1px solid #eee", fontWeight: "bold" }}>
                        {instrument.symbol}
                      </td>
                      <td style={{ padding: "10px", borderBottom: "1px solid #eee" }}>
                        {instrument.name || "—"}
                      </td>
                      <td style={{ padding: "10px", borderBottom: "1px solid #eee" }}>
                        {instrument.exchange || "—"}
                      </td>
                      <td style={{ padding: "10px", borderBottom: "1px solid #eee" }}>
                        <button
                          type="button"
                          onClick={() => removeInstrument(instrument.symbol)}
                          disabled={loading}
                          style={{
                            padding: "6px 12px",
                            background: loading ? "#999" : "#dc3545",
                            color: "white",
                            border: "none",
                            borderRadius: "4px",
                            cursor: loading ? "not-allowed" : "pointer",
                          }}
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Delete Tab (sibling of Load and Status) */}
      {activeTab === "delete" && (
        <div style={{ padding: "20px", background: "#f9f9f9", borderRadius: "4px" }}>
          <h2 style={{ color: "#dc3545" }}>⚠️ Delete Historical Data</h2>
          <form onSubmit={deleteData} style={{ display: "flex", flexDirection: "column", gap: "15px" }}>
            <div>
              <label style={{ display: "block", marginBottom: "10px", fontWeight: "bold" }}>
                Delete Mode
              </label>
              <div style={{ display: "flex", gap: "15px", flexWrap: "wrap" }}>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="symbol-year"
                    checked={deleteMode === "symbol-year"}
                    onChange={(e) => setDeleteMode(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  One Symbol, One Year
                </label>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="all-years"
                    checked={deleteMode === "all-years"}
                    onChange={(e) => setDeleteMode(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  All Years for One Symbol
                </label>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="current-year"
                    checked={deleteMode === "current-year"}
                    onChange={(e) => setDeleteMode(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  All Symbols - Current Year
                </label>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="all"
                    checked={deleteMode === "all"}
                    onChange={(e) => setDeleteMode(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  All Symbols, All Years
                </label>
                <label style={{ display: "flex", alignItems: "center", cursor: "pointer" }}>
                  <input
                    type="radio"
                    value="before-date"
                    checked={deleteMode === "before-date"}
                    onChange={(e) => setDeleteMode(e.target.value)}
                    style={{ marginRight: "5px" }}
                  />
                  All Symbols - Before Date
                </label>
              </div>
            </div>

            {(deleteMode === "symbol-year" || deleteMode === "all-years") && (
              <div>
                <label style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                  Symbol
                </label>
                <input
                  type="text"
                  value={deleteSymbol}
                  onChange={(e) => setDeleteSymbol(e.target.value.toUpperCase())}
                  placeholder="e.g., AAPL"
                  style={{
                    padding: "8px",
                    border: "1px solid #ccc",
                    borderRadius: "4px",
                    width: "150px",
                  }}
                />
              </div>
            )}

            {deleteMode === "symbol-year" && (
              <div>
                <label style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                  Year
                </label>
                <input
                  type="number"
                  value={deleteYear}
                  onChange={(e) => setDeleteYear(parseInt(e.target.value))}
                  min="2000"
                  max={new Date().getFullYear()}
                  style={{
                    padding: "8px",
                    border: "1px solid #ccc",
                    borderRadius: "4px",
                    width: "100px",
                  }}
                />
              </div>
            )}

            {deleteMode === "before-date" && (
              <div>
                <label style={{ display: "block", marginBottom: "5px", fontWeight: "bold" }}>
                  Delete all data before
                </label>
                <input
                  type="date"
                  value={deleteBeforeDate}
                  onChange={(e) => setDeleteBeforeDate(e.target.value)}
                  max={new Date().toISOString().split("T")[0]}
                  style={{
                    padding: "8px",
                    border: "1px solid #ccc",
                    borderRadius: "4px",
                    width: "170px",
                  }}
                />
              </div>
            )}

            <div>
              <button
                type="submit"
                disabled={loading}
                style={{
                  padding: "10px 20px",
                  background: loading ? "#999" : "#dc3545",
                  color: "white",
                  border: "none",
                  borderRadius: "4px",
                  cursor: loading ? "not-allowed" : "pointer",
                  fontWeight: "bold",
                  width: "fit-content",
                }}
              >
                {loading ? "Deleting..." : "🗑️ Delete Data"}
              </button>
            </div>
          </form>

          {message && (
            <div
              style={{
                marginTop: "15px",
                padding: "10px",
                background: message.includes("✅") ? "#d4edda" : "#f8d7da",
                color: message.includes("✅") ? "#155724" : "#721c24",
                border: "1px solid",
                borderRadius: "4px",
              }}
            >
              {message}
            </div>
          )}
        </div>
      )}

      {/* Status Tab */}
      {activeTab === "status" && (
        <div style={{ padding: "20px", background: "#f9f9f9", borderRadius: "4px" }}>
          <h2>Symbol Load Status</h2>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px' }}>
            <button
              onClick={refreshStatusViews}
              style={{
                marginBottom: "15px",
                padding: "8px 16px",
                background: "#17a2b8",
                color: "white",
                border: "none",
                borderRadius: "4px",
                cursor: "pointer",
                fontWeight: "bold",
              }}
            >
              🔄 Refresh Status
            </button>
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '8px',
                padding: '8px 12px',
                background: '#fff7ed',
                border: '1px solid #fcd34d',
                borderRadius: '999px',
                color: '#92400e',
                fontWeight: 'bold',
              }}
            >
              <span>Never loaded:</span>
              <span
                style={{
                  minWidth: '32px',
                  textAlign: 'center',
                  background: '#fde68a',
                  borderRadius: '999px',
                  padding: '4px 10px',
                }}
              >
                {neverLoadedCount}
              </span>
            </div>
          </div>

          {symbolStatus.length === 0 ? (
            <p style={{ color: "#666" }}>No symbols loaded yet.</p>
          ) : (
            <table
              style={{
                width: "100%",
                borderCollapse: "collapse",
                background: "white",
                borderRadius: "4px",
              }}
            >
              <thead>
                <tr style={{ background: "#f5f5f5", borderBottom: "2px solid #ddd" }}>
                  <th style={{ padding: "12px", textAlign: "left", fontWeight: "bold" }}>
                    Symbol
                  </th>
                  <th style={{ padding: "12px", textAlign: "left", fontWeight: "bold" }}>
                    Candle Count
                  </th>
                  <th style={{ padding: "12px", textAlign: "left", fontWeight: "bold" }}>
                    Start Period
                  </th>
                  <th style={{ padding: "12px", textAlign: "left", fontWeight: "bold" }}>
                    End Period
                  </th>
                  <th style={{ padding: "12px", textAlign: "left", fontWeight: "bold" }}>
                    Last Loaded Time
                  </th>
                  <th style={{ padding: "12px", textAlign: "left", fontWeight: "bold" }}>
                    Status
                  </th>
                </tr>
              </thead>
              <tbody>
                {symbolStatus.map((item, idx) => (
                  <tr key={idx} style={{ borderBottom: "1px solid #eee" }}>
                    <td style={{ padding: "12px", fontWeight: "bold" }}>{item.symbol}</td>
                    <td style={{ padding: "12px" }}>{item.candle_count}</td>
                    <td style={{ padding: "12px", fontSize: "0.9em", color: "#666" }}>
                      {item.start_period
                        ? new Date(item.start_period).toLocaleString()
                        : "-"}
                    </td>
                    <td style={{ padding: "12px", fontSize: "0.9em", color: "#666" }}>
                      {item.end_period
                        ? new Date(item.end_period).toLocaleString()
                        : "-"}
                    </td>
                    <td style={{ padding: "12px", fontSize: "0.9em", color: "#666" }}>
                      {item.last_loaded_time
                        ? new Date(item.last_loaded_time).toLocaleString()
                        : "Never"}
                    </td>
                    <td style={{ padding: "12px" }}>
                      <span
                        style={{
                          padding: "4px 8px",
                          borderRadius: "4px",
                          background: item.candle_count > 0 ? "#d4edda" : "#f8d7da",
                          color: item.candle_count > 0 ? "#155724" : "#721c24",
                          fontSize: "0.85em",
                          fontWeight: "bold",
                        }}
                      >
                        {item.candle_count > 0 ? "✅ Loaded" : "⏳ Pending"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

        </div>
      )}

      {/* Live Extract Tab */}
      {activeTab === "live-extract" && (
        <div style={{ padding: "20px", background: "#f9f9f9", borderRadius: "4px" }}>
          <h2>Live Extract (SP500 Universe)</h2>
          <p style={{ marginTop: 0, color: "#666" }}>
            One row per symbol with the latest live refresh timestamp.
          </p>

          <button
            onClick={refreshStatusViews}
            style={{
              marginBottom: "15px",
              padding: "8px 16px",
              background: "#20c997",
              color: "white",
              border: "none",
              borderRadius: "4px",
              cursor: "pointer",
              fontWeight: "bold",
            }}
          >
            🔄 Refresh Live Extract
          </button>

          {latestLiveCandles.length === 0 ? (
            <p style={{ color: "#666" }}>No live timestamps found yet for today.</p>
          ) : (
            <div style={{ maxHeight: "520px", overflowY: "auto", border: "1px solid #e5e5e5", borderRadius: "6px" }}>
              <table
                style={{
                  width: "100%",
                  borderCollapse: "collapse",
                  background: "white",
                }}
              >
                <thead>
                  <tr style={{ background: "#f5f5f5", borderBottom: "2px solid #ddd", position: "sticky", top: 0 }}>
                    <th style={{ padding: "10px", textAlign: "left", fontWeight: "bold" }}>Symbol</th>
                    <th style={{ padding: "10px", textAlign: "left", fontWeight: "bold" }}>Latest Refresh Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {latestLiveCandles.map((item) => (
                    <tr key={item.symbol} style={{ borderBottom: "1px solid #eee" }}>
                      <td style={{ padding: "10px", fontWeight: 700 }}>{item.symbol}</td>
                      <td style={{ padding: "10px", fontSize: "0.9em", color: "#555" }}>
                        {item.timestamp ? new Date(item.timestamp).toLocaleString() : "-"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
