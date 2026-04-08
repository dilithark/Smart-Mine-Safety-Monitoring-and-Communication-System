import { NodeData } from '../types';
import { BarChart, Bar, XAxis, YAxis, ResponsiveContainer, ReferenceLine, Cell } from 'recharts';
import { Wind, Droplets, Thermometer, Gauge, Mountain, Mic } from 'lucide-react';

interface SensorSummaryProps {
  nodes: NodeData[];
}

const sensorConfig = {
  o2: { label: 'Oxygen', unit: '%', icon: Wind, color: '#06b6d4', key: 'o2' },
  co2: { label: 'CO2', unit: 'ppm', icon: Wind, color: '#fb923c', key: 'co2' },
  humidity: { label: 'Humidity', unit: '%', icon: Droplets, color: '#60a5fa', key: 'humidity' },
  temperature: { label: 'Temperature', unit: '°C', icon: Thermometer, color: '#f87171', key: 'temperature' },
  pressure: { label: 'Pressure', unit: 'hPa', icon: Gauge, color: '#a78bfa', key: 'pressure' },
  altitude: { label: 'Altitude', unit: 'm', icon: Mountain, color: '#4ade80', key: 'altitude' },
  microphone: { label: 'Sound Level', unit: 'dB', icon: Mic, color: '#f472b6', key: 'microphone' },
};

export function SensorSummary({ nodes }: SensorSummaryProps) {
  const getSensorStatus = (value: number, sensor: any): 'safe' | 'intermediate' | 'warning' => {
    if (value >= sensor.warningRange.min && value <= sensor.warningRange.max) return 'warning';
    if (value >= sensor.intermediateRange.min && value <= sensor.intermediateRange.max) return 'intermediate';
    return 'safe';
  };

  const renderSensorChart = (sensorType: keyof typeof sensorConfig) => {
    const config = sensorConfig[sensorType];
    const Icon = config.icon;

    const chartData = nodes.map(node => {
      const sensor = node.sensors[sensorType];
      const status = sensor.status === 'on' ? getSensorStatus(sensor.current, sensor) : 'off';

      return {
        node: `N${node.id}`,
        value: sensor.status === 'on' ? sensor.current : 0,
        status,
        safeMax: sensor.safeRange.max,
        warningMin: sensor.warningRange.min,
        isActive: sensor.status === 'on',
      };
    });

    const getBarColor = (status: string) => {
      if (status === 'off') return '#3f3f46';
      if (status === 'warning') return '#ef4444';
      if (status === 'intermediate') return '#f59e0b';
      return '#10b981';
    };

    const activeNodes = chartData.filter(d => d.isActive);
    const avgValue = activeNodes.length > 0
      ? activeNodes.reduce((sum, d) => sum + d.value, 0) / activeNodes.length
      : 0;

    const warningCount = chartData.filter(d => d.status === 'warning').length;
    const cautionCount = chartData.filter(d => d.status === 'intermediate').length;

    return (
      <div key={sensorType} className="rounded-lg bg-zinc-950 border border-zinc-800 p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Icon className="text-zinc-400" size={18} />
            <h3 className="text-white">{config.label}</h3>
          </div>
          <div className="text-right">
            <div className="text-xs text-zinc-600">Average</div>
            <div className="text-sm text-zinc-400">{avgValue.toFixed(1)} {config.unit}</div>
          </div>
        </div>

        {warningCount > 0 && (
          <div className="mb-2 text-xs text-red-400">
            ⚠ {warningCount} node{warningCount !== 1 ? 's' : ''} in warning zone
          </div>
        )}

        <ResponsiveContainer width="100%" height={120}>
          <BarChart data={chartData}>
            <XAxis
              dataKey="node"
              tick={{ fill: '#71717a', fontSize: 11 }}
              axisLine={{ stroke: '#3f3f46' }}
            />
            <YAxis
              tick={{ fill: '#71717a', fontSize: 11 }}
              axisLine={{ stroke: '#3f3f46' }}
              domain={['dataMin - 5', 'dataMax + 5']}
            />
            {chartData[0]?.safeMax && (
              <ReferenceLine
                y={chartData[0].safeMax}
                stroke="#10b981"
                strokeOpacity={0.3}
                strokeDasharray="3 3"
              />
            )}
            {chartData[0]?.warningMin && (
              <ReferenceLine
                y={chartData[0].warningMin}
                stroke="#ef4444"
                strokeOpacity={0.3}
                strokeDasharray="3 3"
              />
            )}
            <Bar dataKey="value" radius={[4, 4, 0, 0]}>
              {chartData.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={getBarColor(entry.status)} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>

        <div className="flex gap-3 mt-2 text-xs text-zinc-600">
          <div className="flex items-center gap-1">
            <div className="w-2 h-2 rounded-full bg-emerald-500"></div>
            <span>Safe</span>
          </div>
          <div className="flex items-center gap-1">
            <div className="w-2 h-2 rounded-full bg-amber-500"></div>
            <span>Caution</span>
          </div>
          <div className="flex items-center gap-1">
            <div className="w-2 h-2 rounded-full bg-red-500"></div>
            <span>Warning</span>
          </div>
          <div className="flex items-center gap-1">
            <div className="w-2 h-2 rounded-full bg-zinc-700"></div>
            <span>Off</span>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="mb-8">
      <h2 className="text-xl mb-4">Sensor Summary - All Nodes</h2>
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {(Object.keys(sensorConfig) as Array<keyof typeof sensorConfig>).map(sensorType =>
          renderSensorChart(sensorType)
        )}
      </div>
    </div>
  );
}
