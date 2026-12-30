import { useEffect, useState } from "react";
import Screener from "./pages/Screener";
import DataLoader from "./pages/DataLoader";
import Admin from "./pages/Admin";
import MAScreener from "./pages/MAScreener";
import RSIScreener from "./pages/RSIScreener";
import ATHScreener from "./pages/ATHScreener";
import BacktestLab from "./pages/BacktestLab";
import RuleSetup from "./pages/RuleSetup";

function App() {
  const [currentPage, setCurrentPage] = useState("screener");
  const [theme, setTheme] = useState(() => {
    const savedTheme = window.localStorage.getItem("trading-terminal-theme");
    return savedTheme === "dark" ? "dark" : "light";
  });

  useEffect(() => {
    window.localStorage.setItem("trading-terminal-theme", theme);
  }, [theme]);

  return (
    <div className="app-shell" data-theme={theme}>
      {/* Navigation Bar */}
      <div
        className="app-nav"
        style={{
          display: "flex",
          background: "#333",
          color: "white",
          padding: "0",
          borderBottom: "2px solid #007bff",
        }}
      >
        <button
          className={`app-nav__button${currentPage === "market" ? " app-nav__button--active" : ""}`}
          onClick={() => setCurrentPage("market")}
          type="button"
        >
          📈 Market
        </button>
        <button
          onClick={() => setCurrentPage("screener")}
          style={{
            padding: "15px 20px",
            background: currentPage === "screener" ? "#007bff" : "#333",
            color: "white",
            border: "none",
            cursor: "pointer",
            fontSize: "16px",
            fontWeight: "bold",
            transition: "background 0.3s",
          }}
          onMouseOver={(e) =>
            currentPage !== "screener" && (e.target.style.background = "#555")
          }
          onMouseOut={(e) =>
            currentPage !== "screener" && (e.target.style.background = "#333")
          }
        >
          📊 Screener
        </button>
        <button
          onClick={() => setCurrentPage("dataloader")}
          style={{
            padding: "15px 20px",
            background: currentPage === "dataloader" ? "#007bff" : "#333",
            color: "white",
            border: "none",
            cursor: "pointer",
            fontSize: "16px",
            fontWeight: "bold",
            transition: "background 0.3s",
          }}
          onMouseOver={(e) =>
            currentPage !== "dataloader" && (e.target.style.background = "#555")
          }
          onMouseOut={(e) =>
            currentPage !== "dataloader" && (e.target.style.background = "#333")
          }
        >
          ⬇️ Data Loader
        </button>
        <button
          onClick={() => setCurrentPage("ma")}
          style={{
            padding: "15px 20px",
            background: currentPage === "ma" ? "#007bff" : "#333",
            color: "white",
            border: "none",
            cursor: "pointer",
            fontSize: "16px",
            fontWeight: "bold",
            transition: "background 0.3s",
          }}
          onMouseOver={(e) =>
            currentPage !== "ma" && (e.target.style.background = "#555")
          }
          onMouseOut={(e) =>
            currentPage !== "ma" && (e.target.style.background = "#333")
          }
        >
          📈 MA Screener
        </button>
        <button
          onClick={() => setCurrentPage("rsi")}
          style={{
            padding: "15px 20px",
            background: currentPage === "rsi" ? "#007bff" : "#333",
            color: "white",
            border: "none",
            cursor: "pointer",
            fontSize: "16px",
            fontWeight: "bold",
            transition: "background 0.3s",
          }}
          onMouseOver={(e) =>
            currentPage !== "rsi" && (e.target.style.background = "#555")
          }
          onMouseOut={(e) =>
            currentPage !== "rsi" && (e.target.style.background = "#333")
          }
        >
          📉 RSI Screener
        </button>
        <button
          onClick={() => setCurrentPage("ath")}
          style={{
            padding: "15px 20px",
            background: currentPage === "ath" ? "#007bff" : "#333",
            color: "white",
            border: "none",
            cursor: "pointer",
            fontSize: "16px",
            fontWeight: "bold",
            transition: "background 0.3s",
          }}
          onMouseOver={(e) =>
            currentPage !== "ath" && (e.target.style.background = "#555")
          }
          onMouseOut={(e) =>
            currentPage !== "ath" && (e.target.style.background = "#333")
          }
        >
          🏆 ATH Screener
        </button>
        <button
          className={`app-nav__button${currentPage === "admin" ? " app-nav__button--active" : ""}`}
          onClick={() => setCurrentPage("admin")}
          type="button"
        >
          ⚙️ Admin
        </button>
        <button
          className={`app-nav__button${currentPage === "backtest" ? " app-nav__button--active" : ""}`}
          onClick={() => setCurrentPage("backtest")}
          type="button"
        >
          🧪 Backtest Lab
        </button>
        <button
          className={`app-nav__button${currentPage === "rules" ? " app-nav__button--active" : ""}`}
          onClick={() => setCurrentPage("rules")}
          type="button"
        >
          🧭 Rule Setup
        </button>
      </div>

      {/* Page Content */}
      <div className="app-content">
        {currentPage === "market" && (
          <Screener fixedMode="live" pageTitle="Market" />
        )}
        {currentPage === "screener" && (
          <Screener fixedMode="history" pageTitle="All Stocks Screener" />
        )}
        {currentPage === "dataloader" && <DataLoader />}
        {currentPage === "ma" && <MAScreener />}
        {currentPage === "rsi" && <RSIScreener />}
        {currentPage === "ath" && <ATHScreener />}
        {currentPage === "admin" && <Admin theme={theme} onThemeChange={setTheme} />}
        {currentPage === "backtest" && <BacktestLab />}
        {currentPage === "rules" && <RuleSetup />}
      </div>
    </div>
  );
}

export default App;