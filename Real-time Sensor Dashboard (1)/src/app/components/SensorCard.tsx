import { SensorData, SensorType } from '../types';
import { MiniChart } from './MiniChart';
import { StatusBadge } from './StatusBadge';
import { Activity, AlertTriangle, Wind, Droplets, Thermometer, Gauge, Mountain, Mic } from 'lucide-react';

interface SensorCardProps {
  type: SensorType;
  data: SensorData;
}

const sensorConfig = {
  o2: { label: 'Oxygen', unit: '%', icon: Wind, color: 'text-cyan-400' },
  co2: { label: 'Carbon Dioxide', unit: 'ppm', icon: Wind, color: 'text-orange-400' },
  humidity: { label: 'Humidity', unit: '%', icon: Droplets, color: 'text-blue-400' },
  temperature: { label: 'Temperature', unit: '°C', icon: Thermometer, color: 'text-red-400' },
  pressure: { label: 'Pressure', unit: 'hPa', icon: Gauge, color: 'text-purple-400' },
  altitude: { label: 'Altitude', unit: 'm', icon: Mountain, color: 'text-green-400' },
  microphone: { label: 'Sound Level', unit: 'dB', icon: Mic, color: 'text-pink-400' },
};

export function SensorCard({ type, data }: SensorCardProps) {
  const config = sensorConfig[type];
  const Icon = config.icon;

  const getStatus = (value: number) => {
    if (value >= data.warningRange.min && value <= data.warningRange.max) return 'warning';
    if (value >= data.intermediateRange.min && value <= data.intermediateRange.max) return 'intermediate';
    return 'safe';
  };

  const status = getStatus(data.current);

  return (
    <div className="rounded-lg bg-zinc-900 border border-zinc-800 p-3">
      <div className="flex items-start justify-between mb-2">
        <div className="flex items-center gap-2">
          <Icon className={`${config.color}`} size={16} />
          <div className="text-xs text-zinc-400">{config.label}</div>
        </div>
        <StatusBadge status={data.status} size="sm" />
      </div>

      {data.status === 'on' ? (
        <>
          <div className="mb-2">
            <div className="flex items-baseline gap-2">
              <span className="text-2xl text-white">{data.current.toFixed(1)}</span>
              <span className="text-sm text-zinc-500">{config.unit}</span>
            </div>
            <div className="flex items-center gap-1 mt-1">
              <StatusBadge status={status} size="sm" />
              {status === 'warning' && (
                <AlertTriangle size={14} className="text-red-400 ml-1" />
              )}
            </div>
          </div>

          <MiniChart data={data} unit={config.unit} />

          <div className="mt-2 space-y-1 text-xs">
            <div className="flex justify-between text-zinc-600">
              <span>Safe: {data.safeRange.min}-{data.safeRange.max} {config.unit}</span>
            </div>
          </div>
        </>
      ) : (
        <div className="py-8 flex items-center justify-center text-zinc-600">
          <Activity size={20} className="opacity-30" />
        </div>
      )}
    </div>
  );
}
