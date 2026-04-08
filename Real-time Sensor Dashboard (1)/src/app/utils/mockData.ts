import { NodeData, SensorData } from '../types';

const locations = [
  'Building A - Floor 1', 'Building A - Floor 2', 'Building A - Floor 3', 'Building A - Floor 4',
  'Building B - Floor 1', 'Building B - Floor 2', 'Building B - Floor 3', 'Building B - Floor 4',
  'Building C - Floor 1', 'Building C - Floor 2', 'Building C - Floor 3', 'Building C - Floor 4',
  'Building D - Floor 1', 'Building D - Floor 2', 'Building D - Floor 3', 'Building D - Floor 4',
];

const getSensorStatus = (value: number, ranges: { safe: [number, number]; intermediate: [number, number]; warning: [number, number] }): 'safe' | 'intermediate' | 'warning' => {
  if (value >= ranges.warning[0] && value <= ranges.warning[1]) return 'warning';
  if (value >= ranges.intermediate[0] && value <= ranges.intermediate[1]) return 'intermediate';
  return 'safe';
};

const generateSensorData = (
  baseValue: number,
  variance: number,
  safeRange: [number, number],
  intermediateRange: [number, number],
  warningRange: [number, number],
  points: number = 20
): SensorData => {
  const history = [];
  const now = Date.now();

  for (let i = points; i >= 0; i--) {
    const randomVariance = (Math.random() - 0.5) * variance * 2;
    const value = baseValue + randomVariance;
    history.push({
      time: now - (i * 3000),
      value: Math.max(0, value),
    });
  }

  const current = history[history.length - 1].value;

  return {
    current,
    history,
    status: Math.random() > 0.1 ? 'on' : 'off',
    safeRange: { min: safeRange[0], max: safeRange[1] },
    intermediateRange: { min: intermediateRange[0], max: intermediateRange[1] },
    warningRange: { min: warningRange[0], max: warningRange[1] },
  };
};

export const generateNodeData = (nodeId: number): NodeData => {
  const isWarningNode = Math.random() > 0.8;
  const isIntermediateNode = !isWarningNode && Math.random() > 0.6;

  return {
    id: nodeId,
    location: locations[nodeId - 1],
    sensors: {
      o2: generateSensorData(
        isWarningNode ? 16 : isIntermediateNode ? 19 : 21,
        2,
        [19.5, 23.5],
        [17, 19.5],
        [0, 17]
      ),
      co2: generateSensorData(
        isWarningNode ? 1200 : isIntermediateNode ? 900 : 450,
        100,
        [0, 800],
        [800, 1000],
        [1000, 2000]
      ),
      humidity: generateSensorData(
        isWarningNode ? 75 : isIntermediateNode ? 65 : 45,
        5,
        [30, 60],
        [60, 70],
        [70, 100]
      ),
      temperature: generateSensorData(
        isWarningNode ? 32 : isIntermediateNode ? 27 : 22,
        2,
        [18, 26],
        [26, 30],
        [30, 45]
      ),
      pressure: generateSensorData(
        isWarningNode ? 980 : isIntermediateNode ? 1000 : 1013,
        10,
        [1000, 1030],
        [980, 1000],
        [900, 980]
      ),
      altitude: generateSensorData(
        100 + (nodeId * 3),
        5,
        [0, 500],
        [500, 1000],
        [1000, 3000]
      ),
      microphone: generateSensorData(
        isWarningNode ? 85 : isIntermediateNode ? 72 : 55,
        8,
        [0, 70],
        [70, 80],
        [80, 120]
      ),
    },
  };
};

export const updateSensorValue = (sensor: SensorData): SensorData => {
  const lastValue = sensor.current;
  const variance = (sensor.safeRange.max - sensor.safeRange.min) * 0.1;
  const change = (Math.random() - 0.5) * variance;
  const newValue = Math.max(0, lastValue + change);

  const newHistory = [...sensor.history.slice(1), {
    time: Date.now(),
    value: newValue,
  }];

  return {
    ...sensor,
    current: newValue,
    history: newHistory,
  };
};

export const getNodeStatus = (node: NodeData): 'safe' | 'intermediate' | 'warning' => {
  const sensorValues = Object.values(node.sensors);

  const hasWarning = sensorValues.some(sensor => {
    if (sensor.status === 'off') return false;
    return sensor.current >= sensor.warningRange.min && sensor.current <= sensor.warningRange.max;
  });

  if (hasWarning) return 'warning';

  const hasIntermediate = sensorValues.some(sensor => {
    if (sensor.status === 'off') return false;
    return sensor.current >= sensor.intermediateRange.min && sensor.current <= sensor.intermediateRange.max;
  });

  if (hasIntermediate) return 'intermediate';

  return 'safe';
};
