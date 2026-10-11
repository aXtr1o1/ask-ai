"use client";

import { useState, useRef, useEffect } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  LineChart,
  Line,
  PieChart,
  Pie
} from "recharts";
import { IconChartBar, IconChartArea, IconChartPie, IconChartLine, IconChevronDown, IconDownload } from "@tabler/icons-react";
import { useTheme } from "./useTheme";
import { useResponsive, getResponsivePieChartSize } from "@/app/hooks/useResponsive";

const CHART_SERIES = Array.from({ length: 8 }, (_, index) => `var(--chart-${index})`);

// ─── Graph Response Interface ────────────────────────────────────────────────
export interface GraphData {
  type: "graph";              // ← backend sets this to "graph"
  chart_type: "bar";          // ← always "bar" — backend doesn't vary by chart type
  context_summary: string;    // ← shown above the chart as title/summary
  label_key: string;          // ← X axis column name (e.g. "DivisionName")
  value_key: string;          // ← Y axis column name (e.g. "result")
  records: Record<string, number | string>[];  // ← raw grouped data for all chart types
}

// ─── Parse Graph Response ────────────────────────────────────────────────────
/**
 * Attempts to parse text as GraphData
 * Returns GraphData if type === "graph", null otherwise
 * Called BEFORE renderLargeDataset() so no confusion between types
 */
export function parseGraphData(text: string): GraphData | null {
  try {
    // Try parsing the text as JSON
    const parsed = JSON.parse(text);

    // Handle session_id wrapper — extract inner response if present
    const inner = (parsed.session_id && parsed.response)
      ? JSON.parse(parsed.response)
      : parsed;

    // DEBUG: Log what we're checking
    console.log("🔍 parseGraphData debug:", {
      hasParsed: !!parsed,
      type: inner?.type,
      isGraph: inner?.type === "graph",
      keys: Object.keys(inner || {}).slice(0, 5),
    });

    // Only return GraphData if type === "graph" — prevents confusion with large_dataset
    if (inner?.type !== "graph") {
      console.warn("❌ Not a graph response. Type:", inner?.type);
      return null;
    }

    console.log("✅ Graph detected! Rendering chart...");
    return inner as GraphData;
  } catch (error) {
    // Not JSON or not a graph response — return null, fall through to next handler
    // We don't log a warning here because this is called for all messages, 
    // and normal text messages will naturally fail to parse as JSON.
    return null;
  }
}

// ─── Download Graph Data as Excel ───────────────────────────────────────────
/* changes done by megnathan: Updated downloadGraphData to show toast only after file is actually saved or when download starts for fallback. */
export async function downloadGraphData(graphData: GraphData) {
  if (!graphData.records || graphData.records.length === 0) return;
  const headers = Object.keys(graphData.records[0]);
  const htmlRows = graphData.records.map(row =>
    `<tr>${headers.map(col => {
      const val = row[col];
      const formatted = String(val);
      const escaped = ('' + formatted)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
      return `<td>${escaped}</td>`;
    }).join('')}</tr>`
  ).join('');

  const htmlContent = `
    <html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel" xmlns="http://www.w3.org/TR/REC-html40">
    <head>
      <meta charset="utf-8">
      <!--[if gte mso 9]><xml><x:ExcelWorkbook><x:ExcelWorksheets><x:ExcelWorksheet><x:Name>Sheet1</x:Name><x:WorksheetOptions><x:DisplayGridlines/></x:WorksheetOptions></x:ExcelWorksheet></x:ExcelWorksheets></x:ExcelWorkbook></xml><![endif]-->
      <style>
        th { font-weight: bold; background-color: #f3f4f6; text-align: left; padding: 8px; }
        td { padding: 4px; }
      </style>
    </head>
    <body>
      <table>
        <thead>
          <tr>
            ${headers.map(col => `<th>${col}</th>`).join('')}
          </tr>
        </thead>
        <tbody>
          ${htmlRows}
        </tbody>
      </table>
    </body>
    </html>
  `;
  const blob = new Blob([htmlContent], { type: 'application/vnd.ms-excel' });

  let savedName = "Nano data.xls";
  let isFallback = false;

  // Try to use File System Access API (Save As dialog)
  if (typeof window !== "undefined" && "showSaveFilePicker" in window) {
    try {
      const handle = await (window as any).showSaveFilePicker({
        suggestedName: "Nano data.xls",
        types: [{
          description: 'Excel File',
          accept: { 'application/vnd.ms-excel': ['.xls'] },
        }],
      });
      const writable = await handle.createWritable();
      await writable.write(blob);
      await writable.close();
      savedName = handle.name;
      isFallback = false;
    } catch (err) {
      // If user cancelled, just return
      if ((err as Error).name === 'AbortError') return;
      console.warn("File picker failed, falling back to default download.", err);
      // Fallback
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.setAttribute("href", url);
      link.setAttribute("download", "Nano data.xls");
      link.style.visibility = 'hidden';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      isFallback = true;
    }
  } else {
    // Fallback for browsers without File System Access API
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.setAttribute("href", url);
    link.setAttribute("download", "Nano data.xls");
    link.style.visibility = 'hidden';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    isFallback = true;
  }

  // Show toast notification
  showFileSavedToast(savedName, isFallback);
}

/* changes done by megnathan: Refactored showFileSavedToast to support fallback messaging and prevent premature 'Saved' notification. */
function showFileSavedToast(filename: string, isFallback: boolean = false) {
  const isDark = document.documentElement.getAttribute("data-theme") !== "light";

  // Theme-aware colours
  const bg = isDark ? "rgba(28, 28, 30, 0.97)" : "rgba(255, 255, 255, 0.97)";
  const border = "var(--color-primary-border)";
  const textColor = isDark ? "#ffffff" : "#1a1a1a";
  const accent = "var(--color-primary-strong)";
  const shadow = isDark ? "0 8px 32px rgba(0,0,0,0.5)" : "0 8px 32px rgba(0,0,0,0.15)";

  const toast = document.createElement("div");
  toast.style.cssText = `
    position: fixed;
    bottom: 32px;
    left: 50%;
    transform: translateX(-50%) translateY(20px);
    background: ${bg};
    border: 1px solid ${border};
    border-radius: 12px;
    padding: 14px 24px;
    color: ${textColor};
    font-size: 14px;
    font-weight: 500;
    box-shadow: ${shadow};
    z-index: 99999;
    display: flex;
    align-items: center;
    gap: 10px;
    opacity: 0;
    transition: opacity 0.3s ease, transform 0.3s ease;
    pointer-events: none;
    white-space: nowrap;
    backdrop-filter: blur(8px);
  `;
  
  if (isFallback) {
    toast.innerHTML = `<span style="color:${accent};font-size:18px;">ℹ</span> <span>Download started...</span>`;
  } else {
    toast.innerHTML = `<span style="color:${accent};font-size:18px;">✓</span> <span>Saved as <strong style="color:${accent};">"${filename}"</strong></span>`;
  }
  
  document.body.appendChild(toast);

  // Animate in
  requestAnimationFrame(() => {
    toast.style.opacity = "1";
    toast.style.transform = "translateX(-50%) translateY(0)";
  });

  // Auto remove after 3s
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateX(-50%) translateY(20px)";
    setTimeout(() => document.body.removeChild(toast), 350);
  }, 3000);
}

// ─── Chart Type Dropdown Component ──────────────────────────────────────────
export type ChartType = 'vertical-bar' | 'horizontal-bar' | 'pie' | 'line';

interface ChartTypeDropdownProps {
  currentType: ChartType;
  onTypeChange: (type: ChartType) => void;
}

function ChartTypeDropdown({ currentType, onTypeChange }: ChartTypeDropdownProps) {
  const { theme } = useTheme();
  const [isOpen, setIsOpen] = useState(false);
  const [isButtonHovered, setIsButtonHovered] = useState(false);
  const [hoveredChartType, setHoveredChartType] = useState<ChartType | null>(null);

  const chartTypes = [
    { type: 'vertical-bar' as ChartType, label: 'Bar Chart', icon: <IconChartBar size={14} /> },
    { type: 'horizontal-bar' as ChartType, label: 'Horizontal Bar', icon: <IconChartArea size={14} /> },
    { type: 'pie' as ChartType, label: 'Pie Chart', icon: <IconChartPie size={14} /> },
    { type: 'line' as ChartType, label: 'Line Chart', icon: <IconChartLine size={14} /> },
  ];

  const selectedChart = chartTypes.find(c => c.type === currentType) || chartTypes[0];

  const handleSelect = (type: ChartType) => {
    onTypeChange(type);
    setIsOpen(false);
  };

  // ─── Theme-aware button styles (inherits from page theme) ───────────
  const buttonBaseStyle = {
    display: 'flex',
    alignItems: 'center',
    gap: '4px',
    padding: '3px 8px',
    background: isButtonHovered || isOpen ? 'var(--color-bg-active)' : 'var(--color-bg-alt)',
    border: isButtonHovered || isOpen ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
    borderRadius: '6px',
    color: 'var(--color-text)',
    fontSize: '11px',
    fontWeight: '500',
    cursor: 'pointer',
    transition: 'all 0.2s ease',
    zIndex: 9998,
  } as const;

  // ─── Theme-aware dropdown menu styles (inherits from page theme) ────
  const dropdownMenuStyle = {
    background: 'var(--color-bg-alt)',
    border: '1px solid var(--color-border)'
  };

  const menuItemTextColor = 'var(--color-text)';
  const menuItemActiveText = 'var(--color-primary)';
  const menuItemActiveBackground = 'var(--color-bg-active)';
  const menuItemHoverBackground = 'var(--color-bg-active)';

  return (
    <div style={{ position: 'relative', overflow: 'visible' }}>
      {/* Dropdown Button — Styling updated reactively from state & theme */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        onMouseEnter={() => setIsButtonHovered(true)}
        onMouseLeave={() => setIsButtonHovered(false)}
        style={buttonBaseStyle}
        title="Chart Type Selector"
      >
        {selectedChart.icon}
        <span>{selectedChart.label}</span>
        <IconChevronDown size={12} style={{ marginLeft: '2px', transform: isOpen ? 'rotate(180deg)' : 'rotate(0deg)', transition: 'transform 0.2s ease' }} />
      </button>

      {/* Dropdown Menu — Opens Upward with page theme styling */}
      {isOpen && (
        <div
          style={{
            position: 'absolute',
            bottom: '100%',
            left: 0,
            marginBottom: '6px',
            ...dropdownMenuStyle,
            borderRadius: '6px',
            boxShadow: theme === "light"
              ? '0 4px 12px rgba(0,0,0,0.1)'
              : '0 4px 12px rgba(0,0,0,0.6)',
            zIndex: 9999,
            minWidth: '160px',
          }}
          onMouseLeave={() => setIsOpen(false)}
        >
          {chartTypes.map((chart) => (
            <button
              key={chart.type}
              onClick={() => handleSelect(chart.type)}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                width: '100%',
                padding: '10px 12px',
                background:
                  hoveredChartType === chart.type
                    ? menuItemHoverBackground
                    : currentType === chart.type
                      ? menuItemActiveBackground
                      : 'transparent',
                border: 'none',
                color: currentType === chart.type ? menuItemActiveText : menuItemTextColor,
                fontSize: '12px',
                fontWeight: currentType === chart.type ? '600' : '500',
                cursor: 'pointer',
                transition: 'all 0.15s ease',
                textAlign: 'left',
              }}
              onMouseEnter={() => setHoveredChartType(chart.type)}
              onMouseLeave={() => setHoveredChartType(null)}
            >
              {chart.icon}
              <span>{chart.label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// Reusable hook: prevent focus/outline and mousedown focus inside chart containers
function usePreventChartFocus() {
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    const onFocus = () => {
      try {
        const active = document.activeElement as HTMLElement | null;
        if (active && active !== document.body) active.blur();
      } catch (e) {
        // ignore
      }
    };

    const onMouseDown = (e: MouseEvent) => {
      // Prevent mouse/touch from focusing SVG/graphic elements which show outlines
      e.preventDefault();
    };

    el.addEventListener('focus', onFocus, true);
    el.addEventListener('mousedown', onMouseDown, true);

    return () => {
      el.removeEventListener('focus', onFocus, true);
      el.removeEventListener('mousedown', onMouseDown, true);
    };
  }, []);

  return ref;
}

// ─── Vertical Bar Chart Component ────────────────────────────────────────────
export function BarChartRenderer({ graphData, currentChartType, onChartTypeChange }: { graphData: GraphData; currentChartType?: ChartType; onChartTypeChange?: (type: ChartType) => void }) {
  const chartRef = usePreventChartFocus();
  const tooltipStyle = {
    background: 'var(--color-bg-alt)',
    border: '1px solid var(--color-border)',
    color: 'var(--color-text)'
  };
  const barCount = Math.min(50, graphData.records.length);
  /** Tighter gaps when many categories so chart fits width without horizontal scroll */
  const barCategoryGap = barCount > 24 ? "4%" : barCount > 12 ? "8%" : "12%";
  const maxBarSize = barCount > 30 ? 24 : barCount > 15 ? 32 : 40;

  return (
    <div className="ai-bubble" style={{ overflow: 'visible', position: 'relative' }}>
      {/* Download Button — Top Right */}
      <div style={{ position: 'absolute', top: 12, right: 12, zIndex: 10 }}>
        <button
          onClick={() => downloadGraphData(graphData)}
          title="Download Data"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '4px 8px',
            borderRadius: '6px',
            background: 'var(--color-primary-soft)',
            color: 'var(--color-primary)',
            border: '1px solid var(--color-primary)',
            cursor: 'pointer',
            fontSize: '11px',
            fontWeight: 600,
            transition: 'all 0.2s ease-in-out',
            backdropFilter: 'blur(8px)',
            transform: 'scale(1)',
            opacity: 0.8,
          }}
          onMouseEnter={e => {
            (e.currentTarget as HTMLElement).style.opacity = '1';
            (e.currentTarget as HTMLElement).style.background = 'var(--color-bg-active)';
          }}
          onMouseLeave={e => {
            (e.currentTarget as HTMLElement).style.opacity = '0.8';
            (e.currentTarget as HTMLElement).style.background = 'var(--color-primary-soft)';
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center' }}>
            <IconDownload size={14} />
          </span>
        </button>
      </div>

      {/* Context summary shown above chart — from backend */}
      <div className="graph-context-summary" style={{ paddingRight: '40px', marginBottom: '32px' }}>
        {graphData.context_summary}
      </div>

      {/* Bar chart fits container width (no forced minWidth — avoids clipped bars + broken scroll) */}
      <div ref={chartRef} className="graph-chart-container" style={{ position: 'relative' }}>
        <div style={{ width: "100%", minWidth: 0, height: "100%", minHeight: 0 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={graphData.records.slice(0, 50)}
              margin={{ top: 12, right: 8, left: 8, bottom: 8 }}
              barCategoryGap={barCategoryGap}
            >
              {/* Subtle grid lines matching dark theme */}
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={true} />

              {/* X Axis — labels hidden (shown in tooltip on hover) */}
              <XAxis
                dataKey={graphData.label_key}
                tick={false}
                height={0}
              />

              {/* Y Axis — value_key column e.g. result / count */}
              <YAxis
                tick={{ fill: "#9CA3AF", fontSize: 10 }}
                width={44}
                domain={[0, "dataMax + 100"]}
                label={{ value: graphData.value_key, angle: -90, position: "insideLeft", offset: -6, style: { fill: "#9CA3AF", fontSize: 10 } }}
              />

              {/* Tooltip on hover — shows label + value */}
              <Tooltip
                contentStyle={{
                  ...tooltipStyle,
                  borderRadius: 8,
                  fontSize: 13,
                  padding: "8px 12px"
                }}
                cursor={{ fill: "var(--chart-hover-fill)", stroke: "var(--chart-hover-stroke)" }}
                // eslint-disable-next-line @typescript-eslint/no-explicit-any
                formatter={(value: any) => {
                  if (typeof value === 'number') return [value.toLocaleString(), graphData.value_key];
                  if (typeof value === 'string') return [value, graphData.value_key];
                  return ["0", graphData.value_key];
                }}
                labelFormatter={(label) => `${graphData.label_key}: ${label}`}
              />

              {/* Bars — alternating gold colors matching your theme */}
              <Bar dataKey={graphData.value_key} radius={[4, 4, 0, 0]} barSize="75%" maxBarSize={maxBarSize} strokeWidth={1}>
                {graphData.records.map((_, index) => (
                  <Cell
                    key={`cell-${index}`}
                    fill={CHART_SERIES[index % CHART_SERIES.length]}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Footer Control Row — Dropdown Left + Group Count Right */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: '10px' }}>
        {/* Chart Type Dropdown — Left Side */}
        {currentChartType && onChartTypeChange && (
          <ChartTypeDropdown currentType={currentChartType} onTypeChange={onChartTypeChange} />
        )}
        {/* Group Count — Right Side */}
        <div className="graph-footer">
          {graphData.records.length} group{graphData.records.length !== 1 ? "s" : ""}
        </div>
      </div>
    </div>
  );
}

// ─── Horizontal Bar Chart Component ──────────────────────────────────────────
export function HorizontalBarChartRenderer({ graphData, currentChartType, onChartTypeChange }: { graphData: GraphData; currentChartType?: ChartType; onChartTypeChange?: (type: ChartType) => void }) {
  const chartRef = usePreventChartFocus();
  const tooltipStyle = {
    background: 'var(--color-bg-alt)',
    border: '1px solid var(--color-border)',
    color: 'var(--color-text)'
  };
  const rowCount = Math.min(50, graphData.records.length);
  /** Enough vertical space for each row without inner scroll */
  const chartHeight = Math.min(720, Math.max(280, rowCount * 17 + 96));

  return (
    <div className="ai-bubble" style={{ overflow: 'visible', position: 'relative' }}>
      {/* Download Button — Top Right */}
      <div style={{ position: 'absolute', top: 12, right: 12, zIndex: 10 }}>
        <button
          onClick={() => downloadGraphData(graphData)}
          title="Download Data"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '4px 8px',
            borderRadius: '6px',
            background: 'var(--color-primary-soft)',
            color: 'var(--color-primary)',
            border: '1px solid var(--color-primary-border)',
            cursor: 'pointer',
            fontSize: '11px',
            fontWeight: 600,
            transition: 'all 0.2s ease-in-out',
            backdropFilter: 'blur(8px)',
            transform: 'scale(1)',
            opacity: 0.8,
          }}
          onMouseEnter={e => {
            (e.currentTarget as HTMLElement).style.opacity = '1';
            (e.currentTarget as HTMLElement).style.background = 'var(--color-bg-active)';
          }}
          onMouseLeave={e => {
            (e.currentTarget as HTMLElement).style.opacity = '0.8';
            (e.currentTarget as HTMLElement).style.background = 'var(--color-primary-soft)';
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center' }}>
            <IconDownload size={14} />
          </span>
        </button>
      </div>

      {/* Context summary shown above chart — from backend */}
      <div className="graph-context-summary" style={{ paddingRight: '40px', marginBottom: '32px' }}>
        {graphData.context_summary}
      </div>

      {/* Bar chart container — enlarged & optimized */}
      <div
        ref={chartRef}
        className="graph-chart-container graph-chart-container--horizontal"
        style={{ position: 'relative', height: chartHeight, maxHeight: '72vh' }}
      >
        <div style={{ width: "100%", minWidth: 0, height: "100%", minHeight: 0 }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={graphData.records.slice(0, 50)}
              margin={{ top: 8, right: 12, left: 8, bottom: 8 }}
              barCategoryGap={Math.min(50, graphData.records.length) > 20 ? "6%" : "12%"}
              layout="vertical"
            >
              {/* Subtle grid lines matching dark theme */}
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />

              {/* Y Axis — labels hidden to move chart left */}
              <YAxis
                dataKey={graphData.label_key}
                type="category"
                tick={false}
                width={0}
                interval={1}
              />

              {/* X Axis — value_key column */}
              <XAxis
                type="number"
                tick={{ fill: "#9CA3AF", fontSize: 9 }}
                domain={[0, "dataMax + 100"]}
              />

              {/* Tooltip on hover — shows label + value */}
              <Tooltip
                contentStyle={{
                  ...tooltipStyle,
                  borderRadius: 8,
                  fontSize: 13,
                  padding: "8px 12px"
                }}
                cursor={{ fill: "var(--chart-hover-fill)", stroke: "var(--chart-hover-stroke)" }}
                formatter={(value: any) => {
                  if (typeof value === 'number') return [value.toLocaleString(), graphData.value_key];
                  if (typeof value === 'string') return [value, graphData.value_key];
                  return ["0", graphData.value_key];
                }}
                labelFormatter={(label) => `${graphData.label_key}: ${label}`}
              />

              {/* Bars — alternating gold colors with uniform height */}
              <Bar dataKey={graphData.value_key} radius={[0, 4, 4, 0]} barSize={14} strokeWidth={1}>
                {graphData.records.map((_, index) => (
                  <Cell
                    key={`cell-${index}`}
                    fill={CHART_SERIES[index % CHART_SERIES.length]}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Footer Control Row — Dropdown Left + Group Count Right */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: '10px' }}>
        {/* Chart Type Dropdown — Left Side */}
        {currentChartType && onChartTypeChange && (
          <ChartTypeDropdown currentType={currentChartType} onTypeChange={onChartTypeChange} />
        )}
        {/* Group Count — Right Side */}
        <div className="graph-footer">
          {graphData.records.length} group{graphData.records.length !== 1 ? "s" : ""}
        </div>
      </div>
    </div>
  );
}

// ─── Line Chart Component ───────────────────────────────────────────────────
export function LineChartRenderer({ graphData, currentChartType, onChartTypeChange }: { graphData: GraphData; currentChartType?: ChartType; onChartTypeChange?: (type: ChartType) => void }) {
  const chartRef = usePreventChartFocus();
  const tooltipStyle = {
    background: 'var(--color-bg-alt)',
    border: '1px solid var(--color-border)',
    color: 'var(--color-text)'
  };
  return (
    <div className="ai-bubble" style={{ overflow: 'visible', position: 'relative' }}>
      {/* Download Button — Top Right */}
      <div style={{ position: 'absolute', top: 12, right: 12, zIndex: 10 }}>
        <button
          onClick={() => downloadGraphData(graphData)}
          title="Download Data"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '4px 8px',
            borderRadius: '6px',
            background: 'var(--color-primary-soft)',
            color: 'var(--color-primary)',
            border: '1px solid var(--color-primary-border)',
            cursor: 'pointer',
            fontSize: '11px',
            fontWeight: 600,
            transition: 'all 0.2s ease-in-out',
            backdropFilter: 'blur(8px)',
            transform: 'scale(1)',
            opacity: 0.8,
          }}
          onMouseEnter={e => {
            (e.currentTarget as HTMLElement).style.opacity = '1';
            (e.currentTarget as HTMLElement).style.background = 'var(--color-bg-active)';
          }}
          onMouseLeave={e => {
            (e.currentTarget as HTMLElement).style.opacity = '0.8';
            (e.currentTarget as HTMLElement).style.background = 'var(--color-primary-soft)';
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center' }}>
            <IconDownload size={14} />
          </span>
        </button>
      </div>

      {/* Context summary shown above chart — from backend */}
      <div className="graph-context-summary" style={{ paddingRight: '40px', marginBottom: '32px' }}>
        {graphData.context_summary}
      </div>

      {/* Line chart container — enlarged & optimized */}
      <div ref={chartRef} className="graph-chart-container" style={{ position: 'relative' }}>
        <div style={{ width: "100%", minWidth: 0, height: "100%", minHeight: 0 }}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={graphData.records.slice(0, 50)}
              margin={{ top: 12, right: 8, left: 8, bottom: 8 }}
            >
              {/* Subtle grid lines matching dark theme */}
              <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />

              {/* X Axis — labels hidden (shown in tooltip on hover) */}
              <XAxis
                dataKey={graphData.label_key}
                tick={false}
                height={0}
              />

              {/* Y Axis — value_key column */}
              <YAxis
                tick={{ fill: "#9CA3AF", fontSize: 10 }}
                width={44}
                domain={[0, "dataMax + 100"]}
                label={{ value: graphData.value_key, angle: -90, position: "insideLeft", offset: -6, style: { fill: "#9CA3AF", fontSize: 10 } }}
              />

              {/* Tooltip on hover — shows label + value */}
              <Tooltip
                contentStyle={{
                  ...tooltipStyle,
                  borderRadius: 8,
                  fontSize: 13,
                  padding: "8px 12px"
                }}
                cursor={{ fill: "var(--chart-hover-fill)", stroke: "var(--chart-hover-stroke)" }}
                formatter={(value: any) => {
                  if (typeof value === 'number') return [value.toLocaleString(), graphData.value_key];
                  if (typeof value === 'string') return [value, graphData.value_key];
                  return ["0", graphData.value_key];
                }}
                labelFormatter={(label) => `${graphData.label_key}: ${label}`}
              />

              {/* Line — gold stroke */}
              <Line
                type="monotone"
                dataKey={graphData.value_key}
                stroke="var(--chart-0)"
                dot={{ fill: "var(--chart-1)", r: 4, strokeWidth: 2, stroke: "var(--color-bg)" }}
                activeDot={{ r: 6 }}
                strokeWidth={3}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Footer Control Row — Dropdown Left + Group Count Right */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: '10px' }}>
        {/* Chart Type Dropdown — Left Side */}
        {currentChartType && onChartTypeChange && (
          <ChartTypeDropdown currentType={currentChartType} onTypeChange={onChartTypeChange} />
        )}
        {/* Group Count — Right Side */}
        <div className="graph-footer">
          {graphData.records.length} group{graphData.records.length !== 1 ? "s" : ""}
        </div>
      </div>
    </div>
  );
}

// ─── Pie Chart Component ────────────────────────────────────────────────────
export function PieChartRenderer({ graphData, currentChartType, onChartTypeChange }: { graphData: GraphData; currentChartType?: ChartType; onChartTypeChange?: (type: ChartType) => void }) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);
  const responsive = useResponsive();
  const chartSize = getResponsivePieChartSize(responsive.screen);
  const tooltipStyle = {
    background: 'var(--color-bg-alt)',
    border: '1px solid var(--color-border)',
    color: 'var(--color-text)'
  };
  const minSliceAngle = responsive.isMobile ? 8 : responsive.isTablet ? 5 : 3;
  const outerRadius = responsive.isMobile ? 98 : responsive.isTablet ? 110 : 120;
  const innerRadius = responsive.isMobile ? 45 : responsive.isTablet ? 48 : 50;
  const highlightedIndex = activeIndex !== null ? activeIndex : selectedIndex;

  // Prepare pie chart data — limit to top 8 slices for readability
  const pieData = graphData.records.slice(0, 8).map((record) => ({
    name: record[graphData.label_key],
    value: record[graphData.value_key] || 0,
  }));

  const COLORS = CHART_SERIES;

  return (
    <div className="ai-bubble" style={{ overflow: 'visible', position: 'relative' }}>
      {/* Download Button — Top Right */}
      <div style={{ position: 'absolute', top: 12, right: 12, zIndex: 10 }}>
        <button
          onClick={() => downloadGraphData(graphData)}
          title="Download Data"
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '4px 8px',
            borderRadius: '6px',
            background: 'var(--color-primary-soft)',
            color: 'var(--color-primary)',
            border: '1px solid var(--color-primary-border)',
            cursor: 'pointer',
            fontSize: '11px',
            fontWeight: 600,
            transition: 'all 0.2s ease-in-out',
            backdropFilter: 'blur(8px)',
            transform: 'scale(1)',
            opacity: 0.8,
          }}
          onMouseEnter={e => {
            (e.currentTarget as HTMLElement).style.opacity = '1';
            (e.currentTarget as HTMLElement).style.background = 'var(--color-bg-active)';
          }}
          onMouseLeave={e => {
            (e.currentTarget as HTMLElement).style.opacity = '0.8';
            (e.currentTarget as HTMLElement).style.background = 'var(--color-primary-soft)';
          }}
        >
          <span style={{ display: 'flex', alignItems: 'center' }}>
            <IconDownload size={14} />
          </span>
        </button>
      </div>

      {/* Context summary shown above chart — from backend */}
      <div className="graph-context-summary" style={{ paddingRight: '40px', marginBottom: '32px' }}>
        {graphData.context_summary}
      </div>

      {/* Pie chart container — responsive size based on screen */}
      <div
        ref={usePreventChartFocus()}
        className="graph-chart-container"
        style={{ position: 'relative', maxWidth: chartSize.containerMaxWidth, margin: '0 auto', border: 'none', boxShadow: 'none', overflow: 'hidden' }}
      >
        <div style={{ width: "100%", minWidth: 0, height: responsive.isShort ? "260px" : chartSize.height, display: 'flex', justifyContent: 'center', alignItems: 'center', border: 'none' }}>
          <ResponsiveContainer width="100%" height={responsive.isShort ? 260 : chartSize.chartHeight}>
            <PieChart margin={{ top: 10, right: responsive.isMobile ? 10 : 40, bottom: 10, left: responsive.isMobile ? 10 : 40 }}>
              <Pie
                data={pieData}
                cx="50%"
                cy="50%"
                labelLine={false}
                label={false}
                outerRadius={responsive.width <= 360 ? 60 : responsive.isMobile ? 75 : responsive.isTablet ? 95 : 110}
                fill="var(--chart-0)"
                dataKey="value"
                onMouseEnter={(_, index) => setActiveIndex(index)}
                onMouseLeave={() => setActiveIndex(null)}
              >
                {pieData.map((entry, index) => (
                  <Cell
                    key={`cell-${index}`}
                    fill={COLORS[index % COLORS.length]}
                    opacity={activeIndex === null || activeIndex === index ? 1 : 0.5}
                  />
                ))}
              </Pie>
              <Tooltip
                cursor={{ fill: "var(--chart-hover-fill)", stroke: "var(--chart-hover-stroke)" }}
                contentStyle={{
                  ...tooltipStyle,
                  borderRadius: 8,
                  fontSize: 13,
                  padding: "8px 12px"
                }}
                content={({ active, payload }: any) => {
                  if (active && payload && payload.length > 0) {
                    const data = payload[0];
                    return (
                      <div
                        style={{
                          ...tooltipStyle,
                          borderRadius: "8px",
                          fontSize: "13px",
                          padding: "8px 12px"
                        }}
                      >
                        <div>{`${graphData.label_key}: ${data.name}`}</div>
                        <div>{`${graphData.value_key}: ${typeof data.value === 'number' ? data.value.toLocaleString() : data.value}`}</div>
                      </div>
                    );
                  }
                  return null;
                }}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Footer Control Row — Dropdown Left + Group Count Right */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingTop: '10px' }}>
        {/* Chart Type Dropdown — Left Side */}
        {currentChartType && onChartTypeChange && (
          <ChartTypeDropdown currentType={currentChartType} onTypeChange={onChartTypeChange} />
        )}
        {/* Group Count — Right Side */}
        <div className="graph-footer">
          {graphData.records.length} group{graphData.records.length !== 1 ? "s" : ""} (showing top {Math.min(8, graphData.records.length)})
        </div>
      </div>
    </div>
  );
}
