import { SensorData } from '../types';
import { LineChart, Line, YAxis, ResponsiveContainer, ReferenceLine } from 'recharts';

interface MiniChartProps {
  data: SensorData;
  unit: string;
}

export function MiniChart({ data }: MiniChartProps) {
  const getStatus = (value: number) => {
    if (value >= data.warningRange.min && value <= data.warningRange.max) return 'warning';
    if (value >= data.intermediateRange.min && value <= data.intermediateRange.max) return 'intermediate';
    return 'safe';
  };

  const status = getStatus(data.current);
  const lineColor = status === 'warning' ? '#ef4444' : status === 'intermediate' ? '#f59e0b' : '#10b981';

  // Add unique index to each data point to avoid duplicate key warnings
  const chartData = data.history.map((point, index) => ({
    ...point,
    id: `${point.time}-${index}`,
  }));

  return (
    <div className="relative h-16 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData}>
          <YAxis domain={['dataMin', 'dataMax']} hide />
          <ReferenceLine y={data.safeRange.max} stroke="#10b981" strokeOpacity={0.2} strokeDasharray="3 3" />
          <ReferenceLine y={data.intermediateRange.max} stroke="#f59e0b" strokeOpacity={0.2} strokeDasharray="3 3" />
          <ReferenceLine y={data.warningRange.min} stroke="#ef4444" strokeOpacity={0.2} strokeDasharray="3 3" />
          <Line
            type="monotone"
            dataKey="value"
            stroke={lineColor}
            strokeWidth={2}
            dot={false}
            animationDuration={300}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
