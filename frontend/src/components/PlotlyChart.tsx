import React, { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';

interface PlotlyChartProps {
  data: any[];
  layout?: Record<string, any>;
  height?: number;
  className?: string;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = ({ data, layout = {}, height = 340, className = '' }) => {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout: Record<string, any> = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(8, 16, 40, 0.45)',
      font: { family: 'Inter, system-ui, sans-serif', color: '#cbd5e1', size: 12 },
      margin: { l: 48, r: 24, t: 36, b: 44 },
      height,
      xaxis: {
        gridcolor: 'rgba(0, 212, 255, 0.08)',
        zerolinecolor: 'rgba(0, 212, 255, 0.16)',
        ...(layout.xaxis || {}),
      },
      yaxis: {
        gridcolor: 'rgba(0, 212, 255, 0.08)',
        zerolinecolor: 'rgba(0, 212, 255, 0.16)',
        ...(layout.yaxis || {}),
      },
      ...layout,
    };

    Plotly.react(el, data, mergedLayout, {
      responsive: true,
      displayModeBar: true,
      displaylogo: false,
      modeBarButtonsToRemove: ['lasso2d', 'select2d'],
    });

    const handleResize = () => {
      if (el) Plotly.Plots.resize(el);
    };
    window.addEventListener('resize', handleResize);
    return () => {
      window.removeEventListener('resize', handleResize);
    };
  }, [data, layout, height]);

  return <div ref={containerRef} className={`w-full ${className}`} />;
};
