import { router } from "expo-router";
import * as SecureStore from "expo-secure-store";
import { useCallback, useEffect, useRef, useState } from "react";
import {
    ActivityIndicator,
    Alert,
    Animated,
    Easing,
    Image,
    ImageSourcePropType,
    Pressable,
    RefreshControl,
    SafeAreaView,
    ScrollView,
    StyleSheet,
    Text,
    View,
} from "react-native";

import { apiRequest } from "../services/api";

type PassportStamp = {
  id: string;
  state_name: string;
  score: number;
  total_questions: number;
  awarded_at: string;
};

type PassportResponse = {
  child_profile_id: string;
  stamps: PassportStamp[];
};

type Destination = {
  name: string;
  emoji: string;
  playable?: boolean;
};

const DESTINATIONS: Destination[] = [
  { name: "West Bengal", emoji: "🐯", playable: true },
  { name: "Rajasthan", emoji: "🏰", playable: true },
  { name: "Kerala", emoji: "🌴", playable: true },
  { name: "Andhra Pradesh", emoji: "🌶️" },
  { name: "Arunachal Pradesh", emoji: "🏔️" },
  { name: "Assam", emoji: "🫖" },
  { name: "Bihar", emoji: "🏛️" },
  { name: "Chhattisgarh", emoji: "🌳" },
  { name: "Goa", emoji: "🏖️" },
  { name: "Gujarat", emoji: "🦁" },
  { name: "Haryana", emoji: "🌾" },
  { name: "Himachal Pradesh", emoji: "🏔️" },
  { name: "Jharkhand", emoji: "🌲" },
  { name: "Karnataka", emoji: "🛕" },
  { name: "Madhya Pradesh", emoji: "🐅" },
  { name: "Maharashtra", emoji: "🏙️" },
  { name: "Manipur", emoji: "🌺" },
  { name: "Meghalaya", emoji: "☁️" },
  { name: "Mizoram", emoji: "🌿" },
  { name: "Nagaland", emoji: "🎭" },
  { name: "Odisha", emoji: "🛕" },
  { name: "Punjab", emoji: "🌾" },
  { name: "Sikkim", emoji: "🏔️" },
  { name: "Tamil Nadu", emoji: "🛕" },
  { name: "Telangana", emoji: "🏛️" },
  { name: "Tripura", emoji: "🌳" },
  { name: "Uttar Pradesh", emoji: "🕌" },
  { name: "Uttarakhand", emoji: "⛰️" },
  { name: "Andaman and Nicobar Islands", emoji: "🏝️" },
  { name: "Chandigarh", emoji: "🌳" },
  { name: "Dadra and Nagar Haveli and Daman and Diu", emoji: "🌊" },
  { name: "Delhi", emoji: "🏛️" },
  { name: "Jammu and Kashmir", emoji: "🏔️" },
  { name: "Ladakh", emoji: "🗻" },
  { name: "Lakshadweep", emoji: "🐚" },
  { name: "Puducherry", emoji: "⛵" },
];

const STAMP_IMAGES: Record<string, ImageSourcePropType> = {
  "West Bengal": require("../../assets/passport/stamps/west-bengal.png"),
  Rajasthan: require("../../assets/passport/stamps/rajasthan.png"),
  Kerala: require("../../assets/passport/stamps/kerala.png"),
  "Andhra Pradesh": require("../../assets/passport/stamps/andhra-pradesh.png"),
  "Arunachal Pradesh": require("../../assets/passport/stamps/arunachal-pradesh.png"),
  Assam: require("../../assets/passport/stamps/assam.png"),
  Bihar: require("../../assets/passport/stamps/bihar.png"),
  Chhattisgarh: require("../../assets/passport/stamps/chhattisgarh.png"),
  Goa: require("../../assets/passport/stamps/goa.png"),
  Gujarat: require("../../assets/passport/stamps/gujarat.png"),
  Haryana: require("../../assets/passport/stamps/haryana.png"),
  "Himachal Pradesh": require("../../assets/passport/stamps/himachal-pradesh.png"),
  Jharkhand: require("../../assets/passport/stamps/jharkhand.png"),
  Karnataka: require("../../assets/passport/stamps/karnataka.png"),
  "Madhya Pradesh": require("../../assets/passport/stamps/madhya-pradesh.png"),
  Maharashtra: require("../../assets/passport/stamps/maharashtra.png"),
  Manipur: require("../../assets/passport/stamps/manipur.png"),
  Meghalaya: require("../../assets/passport/stamps/meghalaya.png"),
  Mizoram: require("../../assets/passport/stamps/mizoram.png"),
  Nagaland: require("../../assets/passport/stamps/nagaland.png"),
  Odisha: require("../../assets/passport/stamps/odisha.png"),
  Punjab: require("../../assets/passport/stamps/punjab.png"),
  Sikkim: require("../../assets/passport/stamps/sikkim.png"),
  "Tamil Nadu": require("../../assets/passport/stamps/tamil-nadu.png"),
  Telangana: require("../../assets/passport/stamps/telangana.png"),
  Tripura: require("../../assets/passport/stamps/tripura.png"),
  "Uttar Pradesh": require("../../assets/passport/stamps/uttar-pradesh.png"),
  Uttarakhand: require("../../assets/passport/stamps/uttarakhand.png"),
  "Andaman and Nicobar Islands": require("../../assets/passport/stamps/andaman-nicobar.png"),
  Chandigarh: require("../../assets/passport/stamps/chandigarh.png"),
  "Dadra and Nagar Haveli and Daman and Diu": require("../../assets/passport/stamps/dadra-nagar-haveli-daman-diu.png"),
  Delhi: require("../../assets/passport/stamps/delhi.png"),
  "Jammu and Kashmir": require("../../assets/passport/stamps/jammu-kashmir.png"),
  Ladakh: require("../../assets/passport/stamps/ladakh.png"),
  Lakshadweep: require("../../assets/passport/stamps/lakshadweep.png"),
  Puducherry: require("../../assets/passport/stamps/puducherry.png"),
};

export default function PassportScreen() {
  const [passport, setPassport] = useState<PassportResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [showAll, setShowAll] = useState(false);

  const translateX = useRef(new Animated.Value(0)).current;
  const animationRef = useRef<Animated.CompositeAnimation | null>(null);

  const [marqueeWidth, setMarqueeWidth] = useState(0);
  const [viewportWidth, setViewportWidth] = useState(0);

  const loadPassport = useCallback(async () => {
    try {
      const profileId = await SecureStore.getItemAsync(
        "explore_india_selected_profile",
      );

      if (!profileId) {
        Alert.alert(
          "Explorer not selected",
          "Please select an explorer first.",
        );
        router.replace("/profiles");
        return;
      }

      const result = await apiRequest<PassportResponse>(
        `/api/quiz/passport/${profileId}`,
      );

      setPassport(result);
    } catch (error) {
      Alert.alert(
        "Couldn't load your passport",
        error instanceof Error ? error.message : "Please try again.",
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadPassport();
  }, [loadPassport]);

  const onRefresh = () => {
    setRefreshing(true);
    loadPassport();
  };

  const earnedStamps = passport?.stamps ?? [];
  const earnedCount = earnedStamps.length;

  const getStamp = (stateName: string) =>
    earnedStamps.find((stamp) => stamp.state_name === stateName);

  // Seamless horizontal marquee for the collected stamps.
  useEffect(() => {
    animationRef.current?.stop();
    translateX.stopAnimation();
    translateX.setValue(0);

    if (earnedCount < 2 || marqueeWidth <= 0 || viewportWidth <= 0) {
      return;
    }

    const duration = Math.max(7000, marqueeWidth * 35);

    const animation = Animated.loop(
      Animated.timing(translateX, {
        toValue: -marqueeWidth,
        duration,
        easing: Easing.linear,
        useNativeDriver: true,
      }),
    );

    animationRef.current = animation;
    animation.start();

    return () => {
      animation.stop();
      animationRef.current = null;
    };
  }, [earnedCount, marqueeWidth, viewportWidth, translateX]);

  const showStampDetails = (stamp: PassportStamp) => {
    Alert.alert(
      `📍 ${stamp.state_name}`,
      `You collected this destination stamp!\n\nQuiz score: ${stamp.score}/${stamp.total_questions}\n\nKeep exploring India to collect more stamps.`,
      [{ text: "Wonderful!" }],
    );
  };

  const renderStampCard = (
    destination: Destination,
    stamp: PassportStamp,
    compact = false,
  ) => (
    <Pressable
      key={destination.name}
      style={[styles.stampCard, compact && styles.marqueeStampCard]}
      onPress={() => showStampDetails(stamp)}
    >
      <Image
        source={STAMP_IMAGES[destination.name]}
        style={compact ? styles.marqueeStampImage : styles.stampImage}
        resizeMode="contain"
        fadeDuration={0}
      />

      <Text style={styles.stampName} numberOfLines={2}>
        {destination.name}
      </Text>

      <Text style={styles.stampScore}>
        {stamp.score}/{stamp.total_questions} correct
      </Text>
    </Pressable>
  );

  const renderEmptyCard = (destination: Destination) => (
    <View key={destination.name} style={styles.emptyCard}>
      <View style={styles.emptyStampCircle}>
        <Text style={styles.emptyEmoji}>{destination.emoji}</Text>
      </View>

      <Text style={styles.emptyName} numberOfLines={2}>
        {destination.name}
      </Text>

      <Text style={styles.emptyStatus}>
        {destination.playable ? "Ready to explore" : "Coming soon"}
      </Text>
    </View>
  );

  const marqueeCopies =
    marqueeWidth > 0 && viewportWidth > 0
      ? Math.max(2, Math.ceil(viewportWidth / marqueeWidth) + 2)
      : 3;

  if (loading) {
    return (
      <SafeAreaView style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#D97732" />
        <Text style={styles.loadingText}>Opening your passport...</Text>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} />
        }
      >
        <Pressable style={styles.backButton} onPress={() => router.back()}>
          <Text style={styles.backText}>← Back to Adventure</Text>
        </Pressable>

        {/* Collection progress */}
        <View style={styles.hero}>
          <Text style={styles.heroEmoji}>📖</Text>
          <Text style={styles.heroTitle}>My India Collection</Text>
          <Text style={styles.heroSubtitle}>Every stamp tells a story!</Text>

          <View style={styles.progressCard}>
            <View style={styles.progressTop}>
              <Text style={styles.progressNumber}>{earnedCount} / 36</Text>
              <Text style={styles.progressPercent}>
                {Math.round((earnedCount / 36) * 100)}%
              </Text>
            </View>

            <View style={styles.progressTrack}>
              <View
                style={[
                  styles.progressFill,
                  {
                    width: `${Math.min((earnedCount / 36) * 100, 100)}%`,
                  },
                ]}
              />
            </View>

            <Text style={styles.progressLabel}>
              Destination stamps collected
            </Text>
          </View>
        </View>

        {/* Collected stamp marquee */}
        <View style={styles.sectionHeader}>
          <View>
            <Text style={styles.sectionTitle}>Collected Stamps</Text>
            <Text style={styles.sectionSubtitle}>Your adventures so far</Text>
          </View>

          <View style={styles.countBadge}>
            <Text style={styles.countBadgeText}>{earnedCount}</Text>
          </View>
        </View>

        {earnedCount > 0 ? (
          <View
            style={styles.marqueeViewport}
            onLayout={(event) =>
              setViewportWidth(event.nativeEvent.layout.width)
            }
          >
            <Animated.View
              style={[
                styles.marqueeTrack,
                {
                  transform: [{ translateX }],
                },
              ]}
            >
              {Array.from({ length: earnedCount >= 2 ? marqueeCopies : 1 }).map(
                (_, copyIndex) => (
                  <View
                    key={`stamp-group-${copyIndex}`}
                    style={styles.marqueeGroup}
                    onLayout={
                      copyIndex === 0
                        ? (event) =>
                            setMarqueeWidth(event.nativeEvent.layout.width)
                        : undefined
                    }
                  >
                    {DESTINATIONS.filter((destination) =>
                      getStamp(destination.name),
                    ).map((destination) => {
                      const stamp = getStamp(destination.name)!;

                      return renderStampCard(destination, stamp, true);
                    })}
                  </View>
                ),
              )}
            </Animated.View>
          </View>
        ) : (
          <View style={styles.emptyCollection}>
            <Text style={styles.emptyCollectionEmoji}>🎒</Text>
            <Text style={styles.emptyCollectionTitle}>
              Your collection starts here!
            </Text>
            <Text style={styles.emptyCollectionText}>
              Complete a destination quiz to earn your first stamp.
            </Text>
          </View>
        )}

        {earnedCount >= 2 && (
          <Text style={styles.marqueeHint}>
            ✨ Your collected stamps are on the move!
          </Text>
        )}

        {/* Expandable complete collection */}
        <Pressable
          style={styles.expandButton}
          onPress={() => setShowAll((previous) => !previous)}
        >
          <View>
            <Text style={styles.expandTitle}>
              {showAll ? "Hide Full Collection" : "View All 36 Destinations"}
            </Text>
            <Text style={styles.expandSubtitle}>
              {showAll
                ? "Return to your collected stamps"
                : "See collected and upcoming stamps"}
            </Text>
          </View>

          <Text style={styles.expandArrow}>{showAll ? "▲" : "▼"}</Text>
        </Pressable>

        {showAll && (
          <View style={styles.allCollection}>
            <View style={styles.allCollectionHeader}>
              <Text style={styles.allCollectionTitle}>All Destinations</Text>
              <Text style={styles.allCollectionCount}>
                {earnedCount} collected · {36 - earnedCount} remaining
              </Text>
            </View>

            <View style={styles.destinationGrid}>
              {DESTINATIONS.map((destination) => {
                const stamp = getStamp(destination.name);

                return stamp
                  ? renderStampCard(destination, stamp)
                  : renderEmptyCard(destination);
              })}
            </View>
          </View>
        )}

        {/* Continue adventure */}
        <View style={styles.footerCard}>
          <Text style={styles.footerEmoji}>🚂</Text>
          <Text style={styles.footerTitle}>Your journey continues!</Text>
          <Text style={styles.footerText}>
            Discover new places, learn amazing things and collect more
            destination stamps.
          </Text>

          <Pressable
            style={styles.adventureButton}
            onPress={() => router.replace("/explore")}
          >
            <Text style={styles.adventureButtonText}>Continue Adventure</Text>
          </Pressable>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#FFF8EC",
  },
  loadingContainer: {
    flex: 1,
    backgroundColor: "#FFF8EC",
    justifyContent: "center",
    alignItems: "center",
  },
  loadingText: {
    marginTop: 14,
    color: "#765B43",
    fontSize: 16,
    fontWeight: "600",
  },
  scrollContent: {
    padding: 16,
    paddingBottom: 35,
  },
  backButton: {
    alignSelf: "flex-start",
    paddingVertical: 9,
    paddingHorizontal: 13,
    backgroundColor: "#F4E8D5",
    borderRadius: 12,
    marginBottom: 15,
  },
  backText: {
    color: "#704D32",
    fontWeight: "700",
    fontSize: 13,
  },
  hero: {
    backgroundColor: "#F8E5C7",
    borderRadius: 22,
    padding: 18,
    alignItems: "center",
    marginBottom: 24,
  },
  heroEmoji: {
    fontSize: 38,
  },
  heroTitle: {
    fontSize: 23,
    fontWeight: "900",
    color: "#714526",
    textAlign: "center",
    marginTop: 4,
  },
  heroSubtitle: {
    fontSize: 13,
    color: "#906B4B",
    marginTop: 5,
  },
  progressCard: {
    width: "100%",
    backgroundColor: "#FFF9EF",
    borderRadius: 16,
    padding: 14,
    marginTop: 16,
  },
  progressTop: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 9,
  },
  progressNumber: {
    fontSize: 25,
    fontWeight: "900",
    color: "#D97732",
  },
  progressPercent: {
    fontSize: 14,
    fontWeight: "900",
    color: "#70A66B",
  },
  progressTrack: {
    height: 9,
    width: "100%",
    backgroundColor: "#EBDCC7",
    borderRadius: 10,
    overflow: "hidden",
  },
  progressFill: {
    height: "100%",
    backgroundColor: "#70A66B",
    borderRadius: 10,
  },
  progressLabel: {
    fontSize: 11,
    color: "#80634A",
    marginTop: 8,
    fontWeight: "600",
  },
  sectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 13,
  },
  sectionTitle: {
    fontSize: 19,
    fontWeight: "900",
    color: "#67452F",
  },
  sectionSubtitle: {
    fontSize: 12,
    color: "#92775E",
    marginTop: 4,
  },
  countBadge: {
    backgroundColor: "#F1D8B5",
    minWidth: 34,
    height: 34,
    borderRadius: 17,
    alignItems: "center",
    justifyContent: "center",
  },
  countBadgeText: {
    color: "#89572E",
    fontSize: 14,
    fontWeight: "900",
  },
  marqueeViewport: {
    width: "100%",
    overflow: "hidden",
    backgroundColor: "#F4E8D5",
    borderRadius: 18,
    paddingVertical: 13,
  },
  marqueeTrack: {
    flexDirection: "row",
    alignItems: "center",
  },
  marqueeGroup: {
    flexDirection: "row",
    alignItems: "center",
    gap: 11,
    paddingHorizontal: 10,
  },
  stampCard: {
    width: "31%",
    backgroundColor: "#F5E8D2",
    borderRadius: 14,
    padding: 8,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#E3CFAC",
    marginBottom: 8,
  },
  marqueeStampCard: {
    width: 112,
    minHeight: 132,
    marginBottom: 0,
    backgroundColor: "#FFF9EF",
  },
  stampImage: {
    width: 76,
    height: 76,
  },
  marqueeStampImage: {
    width: 70,
    height: 70,
  },
  stampName: {
    fontSize: 10,
    fontWeight: "800",
    color: "#76583D",
    textAlign: "center",
    marginTop: 4,
    minHeight: 27,
  },
  stampScore: {
    fontSize: 9,
    color: "#64814C",
    fontWeight: "800",
    marginTop: 3,
  },
  marqueeHint: {
    textAlign: "center",
    fontSize: 11,
    color: "#987A59",
    marginTop: 9,
    fontWeight: "600",
  },
  emptyCollection: {
    backgroundColor: "#F4E8D5",
    borderRadius: 18,
    padding: 24,
    alignItems: "center",
  },
  emptyCollectionEmoji: {
    fontSize: 38,
  },
  emptyCollectionTitle: {
    fontSize: 16,
    fontWeight: "900",
    color: "#704B2F",
    marginTop: 8,
  },
  emptyCollectionText: {
    fontSize: 12,
    color: "#866B52",
    textAlign: "center",
    marginTop: 6,
    lineHeight: 18,
  },
  expandButton: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#F8E5C7",
    borderRadius: 16,
    padding: 15,
    marginTop: 20,
  },
  expandTitle: {
    fontSize: 14,
    fontWeight: "900",
    color: "#704B2F",
  },
  expandSubtitle: {
    fontSize: 11,
    color: "#987A59",
    marginTop: 4,
  },
  expandArrow: {
    fontSize: 17,
    color: "#B8793C",
    fontWeight: "900",
    paddingHorizontal: 5,
  },
  allCollection: {
    backgroundColor: "#FFFDF8",
    borderRadius: 18,
    padding: 12,
    marginTop: 12,
    borderWidth: 1,
    borderColor: "#EBDCC7",
  },
  allCollectionHeader: {
    marginBottom: 13,
  },
  allCollectionTitle: {
    fontSize: 17,
    fontWeight: "900",
    color: "#704B2F",
  },
  allCollectionCount: {
    fontSize: 11,
    color: "#987A59",
    marginTop: 4,
  },
  destinationGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
  },
  emptyCard: {
    width: "31%",
    minHeight: 125,
    backgroundColor: "#F8F1E5",
    borderRadius: 14,
    padding: 8,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#E8D9C1",
    borderStyle: "dashed",
    marginBottom: 8,
  },
  emptyStampCircle: {
    width: 76,
    height: 76,
    borderRadius: 40,
    borderWidth: 1.5,
    borderColor: "#C8AE85",
    borderStyle: "dashed",
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#FDF8EE",
  },
  emptyEmoji: {
    fontSize: 32,
    opacity: 0.65,
  },
  emptyName: {
    fontSize: 10,
    fontWeight: "800",
    color: "#806B55",
    textAlign: "center",
    marginTop: 5,
  },
  emptyStatus: {
    fontSize: 9,
    color: "#A28D78",
    marginTop: 4,
    textAlign: "center",
  },
  footerCard: {
    backgroundColor: "#F4E8D5",
    borderRadius: 20,
    padding: 20,
    alignItems: "center",
    marginTop: 22,
  },
  footerEmoji: {
    fontSize: 36,
  },
  footerTitle: {
    fontSize: 18,
    fontWeight: "900",
    color: "#704B2F",
    marginTop: 7,
  },
  footerText: {
    fontSize: 12,
    color: "#866B52",
    textAlign: "center",
    lineHeight: 19,
    marginTop: 7,
  },
  adventureButton: {
    backgroundColor: "#D97732",
    borderRadius: 14,
    paddingVertical: 13,
    paddingHorizontal: 24,
    marginTop: 16,
  },
  adventureButtonText: {
    color: "#FFFFFF",
    fontWeight: "800",
    fontSize: 13,
  },
});
