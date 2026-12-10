import React from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { buildPriceChartLabel } from "../../utils/format";

export default function PriceChartPanel({ selectedTicker, prices }) {
  const priceChartLabel = buildPriceChartLabel(selectedTicker, prices);

  return (
    <div className="panel">
      <div className="panel-header">
        <h2 className="panel-title">{selectedTicker} vs Nifty 50 (Rebased = 100)</h2>
      </div>
      {prices.length > 0 ? (
        <>
          <div role="img" aria-label={priceChartLabel} style={{ width: "100%", height: 250 }}>
            <ResponsiveContainer>
              <LineChart data={prices}>
                <CartesianGrid stroke="#e6dfd7" strokeDasharray="3 3" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={45} />
                <YAxis tick={{ fontSize: 11 }} domain={["auto", "auto"]} />
                <Tooltip />
                <Line
                  type="monotone"
                  dataKey="stock_rebased"
                  name={selectedTicker}
                  stroke="#6b4423"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="nifty_rebased"
                  name="Nifty 50"
                  stroke="#141210"
                  strokeWidth={1.5}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="sr-only">{priceChartLabel}</p>
        </>
      ) : (
        <p>No price data from sources.</p>
      )}
    </div>
  );
}
