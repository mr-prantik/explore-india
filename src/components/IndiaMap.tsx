import { useState } from "react";
import { Alert, StyleSheet, Text, View } from "react-native";
import Svg, { Path, Text as SvgText } from "react-native-svg";

interface MapFeature {
  id: string;
  name: string;
  category: "state" | "union_territory";
  playable: boolean;
  path: string;
  label: {
    x: number;
    y: number;
  };
}

interface IndiaMapData {
  viewBox: string;
  width: number;
  height: number;
  featureCount: number;
  stateCount: number;
  unionTerritoryCount: number;
  features: MapFeature[];
}

interface IndiaMapProps {
  onSelectState?: (name: string) => void;
}

const mapData = require("../../assets/maps/india-map.json") as IndiaMapData;

const PLAYABLE_COLORS: Record<string, string> = {
  "West Bengal": "#F4A261",
  Rajasthan: "#E9B872",
  Kerala: "#75B99A",
};

export default function IndiaMap({ onSelectState }: IndiaMapProps) {
  const [selectedState, setSelectedState] = useState<string | null>(null);

  function handleStatePress(feature: MapFeature) {
    if (!feature.playable) {
      Alert.alert(
        "Coming Soon! ✨",
        `${feature.name} will be available in a future adventure.`,
      );
      return;
    }

    setSelectedState(feature.name);
    onSelectState?.(feature.name);
  }

  const selectedFeature = mapData.features.find(
    (feature) => feature.name === selectedState,
  );

  return (
    <View style={styles.container}>
      <View style={styles.mapCard}>
        <View style={styles.mapHeading}>
          <Text style={styles.mapTitle}>Discover India</Text>
          <Text style={styles.mapSubtitle}>
            Tap a colourful destination to begin!
          </Text>
        </View>

        <Svg
          width="100%"
          height={510}
          viewBox={mapData.viewBox}
          preserveAspectRatio="xMidYMid meet"
        >
          {mapData.features.map((feature) => {
            const isSelected = selectedState === feature.name;

            const fillColor = feature.playable
              ? (PLAYABLE_COLORS[feature.name] ?? "#E9B872")
              : "#DCE5D6";

            return (
              <Path
                key={feature.id}
                d={feature.path}
                fill={fillColor}
                stroke={isSelected ? "#285B40" : "#FFFFFF"}
                strokeWidth={isSelected ? 2.5 : 1.2}
                strokeLinejoin="round"
                opacity={feature.playable ? 1 : 0.82}
                onPress={() => handleStatePress(feature)}
              />
            );
          })}

          {mapData.features
            .filter((feature) => feature.playable)
            .map((feature) => (
              <SvgText
                key={`label-${feature.id}`}
                x={feature.label.x}
                y={feature.label.y}
                fontSize={10}
                fontWeight="bold"
                fill="#453A2D"
                textAnchor="middle"
                pointerEvents="none"
              >
                {feature.name === "West Bengal" ? "West Bengal" : feature.name}
              </SvgText>
            ))}
        </Svg>

        <View style={styles.legend}>
          <View style={styles.legendItem}>
            <View style={[styles.legendDot, { backgroundColor: "#F4A261" }]} />
            <Text style={styles.legendText}>Explore now</Text>
          </View>

          <View style={styles.legendItem}>
            <View style={[styles.legendDot, { backgroundColor: "#DCE5D6" }]} />
            <Text style={styles.legendText}>Coming soon</Text>
          </View>
        </View>
      </View>

      {selectedFeature ? (
        <View style={styles.selectionCard}>
          <Text style={styles.selectionEmoji}>
            {selectedFeature.name === "West Bengal"
              ? "🐯"
              : selectedFeature.name === "Rajasthan"
                ? "🏰"
                : "🐘"}
          </Text>

          <View style={styles.selectionInfo}>
            <Text style={styles.selectionTitle}>{selectedFeature.name}</Text>
            <Text style={styles.selectionDescription}>
              Your next adventure is waiting!
            </Text>
          </View>

          <Text style={styles.readyBadge}>Ready!</Text>
        </View>
      ) : (
        <View style={styles.hintCard}>
          <Text style={styles.hintText}>
            🚂 Choose West Bengal, Rajasthan or Kerala to start exploring!
          </Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    width: "100%",
  },
  mapCard: {
    backgroundColor: "#FFFDF6",
    borderRadius: 24,
    padding: 12,
    borderWidth: 1,
    borderColor: "#F0E8D8",
  },
  mapHeading: {
    alignItems: "center",
    paddingTop: 10,
    paddingBottom: 4,
  },
  mapTitle: {
    fontSize: 22,
    fontWeight: "bold",
    color: "#285B40",
  },
  mapSubtitle: {
    fontSize: 13,
    color: "#777C6D",
    marginTop: 5,
  },
  legend: {
    flexDirection: "row",
    justifyContent: "center",
    flexWrap: "wrap",
    gap: 20,
    paddingVertical: 12,
  },
  legendItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 7,
  },
  legendDot: {
    width: 12,
    height: 12,
    borderRadius: 6,
  },
  legendText: {
    fontSize: 12,
    color: "#596252",
  },
  selectionCard: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#E4F1DF",
    borderRadius: 20,
    padding: 16,
    marginTop: 14,
    gap: 12,
  },
  selectionEmoji: {
    fontSize: 36,
  },
  selectionInfo: {
    flex: 1,
  },
  selectionTitle: {
    fontSize: 18,
    fontWeight: "bold",
    color: "#285B40",
  },
  selectionDescription: {
    fontSize: 12,
    color: "#64745E",
    marginTop: 3,
  },
  readyBadge: {
    backgroundColor: "#FFFFFF",
    color: "#287A50",
    fontWeight: "bold",
    fontSize: 12,
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: 12,
    overflow: "hidden",
  },
  hintCard: {
    backgroundColor: "#FFF0D9",
    padding: 15,
    borderRadius: 16,
    marginTop: 14,
  },
  hintText: {
    color: "#76562E",
    textAlign: "center",
    fontSize: 13,
    lineHeight: 20,
  },
});
