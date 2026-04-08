export interface SensorReading {
  value: number;
  timestamp: number;
  status: 'safe' | 'intermediate' | 'warning';
}

export interface SensorData {
  current: number;
  history: { time: number; value: number }[];
  status: 'on' | 'off';
  safeRange: { min: number; max: number };
  intermediateRange: { min: number; max: number };
  warningRange: { min: number; max: number };
}

export interface NodeData {
  id: number;
  location: string;
  sensors: {
    o2: SensorData;
    co2: SensorData;
    humidity: SensorData;
    temperature: SensorData;
    pressure: SensorData;
    altitude: SensorData;
    microphone: SensorData;
  };
}

export type SensorType = keyof NodeData['sensors'];
