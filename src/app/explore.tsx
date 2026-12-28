import { router } from "expo-router";
import * as SecureStore from "expo-secure-store";
import { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";

import IndiaMap from "@/components/IndiaMap";
import { apiRequest } from "@/services/api";

interface ChildProfile {
  id: string;
  profile_slot: "A" | "B";
  nickname: string;
  age_band: string;
  avatar_appearance: string;
  outfit: string;
}

export default function ExploreScreen() {
  const [profile, setProfile] = useState<ChildProfile | null>(null);
  const [loading, setLoading] = useState(true);

  const scrollRef = useRef<ScrollView>(null);
  const [mapOffset, setMapOffset] = useState(0);

  useEffect(() => {
    loadProfile();
  }, []);

  async function loadProfile() {
    try {
      const selectedProfileId = await SecureStore.getItemAsync(
        "explore_india_selected_profile",
      );

      if (!selectedProfileId) {
        router.replace("/profiles");
        return;
      }

      const profiles = await apiRequest<ChildProfile[]>("/api/child-profiles/");

      const selectedProfile = profiles.find(
        (item) => item.id === selectedProfileId,
      );

      if (!selectedProfile) {
        await SecureStore.deleteItemAsync("explore_india_selected_profile");
        router.replace("/profiles");
        return;
      }

      setProfile(selectedProfile);
    } catch (error) {
      Alert.alert(
        "Something went wrong",
        error instanceof Error
          ? error.message
          : "Could not load your explorer profile.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function switchProfile() {
    await SecureStore.deleteItemAsync("explore_india_selected_profile");
    router.replace("/profiles");
  }

  function scrollToMap() {
    scrollRef.current?.scrollTo({
      y: mapOffset,
      animated: true,
    });
  }

  if (loading) {
    return (
      <SafeAreaView style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#397653" />
        <Text style={styles.loadingText}>Preparing your adventure...</Text>
      </SafeAreaView>
    );
  }

  if (!profile) {
    return (
      <SafeAreaView style={styles.loadingContainer}>
        <Text style={styles.loadingText}>Opening your adventure...</Text>
      </SafeAreaView>
    );
  }

  const avatar = profile.avatar_appearance === "female" ? "👧" : "🧒";

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScrollView
        ref={scrollRef}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        {/* Header */}
        <View style={styles.header}>
          <View>
            <Text style={styles.greeting}>Namaste! 👋</Text>
            <Text style={styles.headerSubtitle}>
              Ready for a new discovery?
            </Text>
          </View>

          <Pressable style={styles.profileButton} onPress={switchProfile}>
            <Text style={styles.profileAvatar}>{avatar}</Text>
            <View>
              <Text style={styles.profileName}>{profile.nickname}</Text>
              <Text style={styles.switchText}>Switch explorer</Text>
            </View>
          </Pressable>
        </View>

        {/* Main adventure card */}
        <View style={styles.heroCard}>
          <Text style={styles.heroEyebrow}>YOUR NEXT BIG ADVENTURE</Text>

          <Text style={styles.heroTitle}>Your India adventure awaits!</Text>

          <Text style={styles.heroDescription}>
            Hop aboard our magical train and discover the wonderful places,
            people and traditions of India.
          </Text>

          <View style={styles.trainIllustration}>
            <Text style={styles.trainEmoji}>🚂</Text>
            <Text style={styles.cloudEmoji}>☁️</Text>
            <Text style={styles.starEmoji}>✨</Text>
          </View>

          <Pressable style={styles.startButton} onPress={scrollToMap}>
            <Text style={styles.startButtonText}>Start Exploring</Text>
            <Text style={styles.buttonArrow}> →</Text>
          </Pressable>
        </View>

        {/* India map */}
        <View
          style={styles.mapSection}
          onLayout={(event) => {
            setMapOffset(event.nativeEvent.layout.y);
          }}
        >
          <Text style={styles.sectionTitle}>Where shall we go today?</Text>

          <Text style={styles.sectionSubtitle}>
            Pick a colourful destination on the map!
          </Text>

          <IndiaMap
            onSelectState={(name) => {
              router.push({
                pathname: "/arrival",
                params: { state: name },
              });
            }}
          />
        </View>

        {/* Adventure book */}
        <View style={styles.adventureBook}>
          <Text style={styles.sectionTitle}>Your Adventure Book 📖</Text>

          <Text style={styles.sectionSubtitle}>
            Everything you collect along the way.
          </Text>

          <View style={styles.featureGrid}>
            {/* My Passport */}
            <Pressable
              style={styles.featureCard}
              onPress={() => router.push("/passport")}
            >
              <Text style={styles.featureEmoji}>🛂</Text>
              <Text style={styles.featureTitle}>My Passport</Text>
              <Text style={styles.featureDescription}>
                Collect destination stamps!
              </Text>
            </Pressable>

            {/* My Rewards */}
            <Pressable
              style={styles.featureCard}
              onPress={() =>
                Alert.alert(
                  "Coming soon!",
                  "Your adventure rewards are being prepared.",
                )
              }
            >
              <Text style={styles.featureEmoji}>⭐</Text>
              <Text style={styles.featureTitle}>My Rewards</Text>
              <Text style={styles.featureDescription}>
                See your adventure rewards.
              </Text>
            </Pressable>

            {/* India Map */}
            <Pressable style={styles.featureCard} onPress={scrollToMap}>
              <Text style={styles.featureEmoji}>🗺️</Text>
              <Text style={styles.featureTitle}>India Map</Text>
              <Text style={styles.featureDescription}>
                Discover places across India.
              </Text>
            </Pressable>

            {/* Journeys */}
            <Pressable
              style={styles.featureCard}
              onPress={() =>
                Alert.alert(
                  "Coming soon!",
                  "Exciting travel journeys are being prepared.",
                )
              }
            >
              <Text style={styles.featureEmoji}>🚂</Text>
              <Text style={styles.featureTitle}>Journeys</Text>
              <Text style={styles.featureDescription}>
                Find exciting travel adventures.
              </Text>
            </Pressable>
          </View>
        </View>

        <Text style={styles.footer}>Made with ❤️ for little explorers</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#FFF8EC",
  },
  scrollContent: {
    paddingHorizontal: 18,
    paddingTop: 12,
    paddingBottom: 35,
  },
  loadingContainer: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    backgroundColor: "#FFF8EC",
  },
  loadingText: {
    marginTop: 12,
    color: "#397653",
    fontSize: 15,
    fontWeight: "600",
  },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 22,
  },
  greeting: {
    fontSize: 24,
    fontWeight: "800",
    color: "#285B40",
  },
  headerSubtitle: {
    fontSize: 13,
    color: "#82796B",
    marginTop: 3,
  },
  profileButton: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#FFFFFF",
    paddingVertical: 9,
    paddingHorizontal: 11,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "#EFE5D5",
  },
  profileAvatar: {
    fontSize: 27,
    marginRight: 8,
  },
  profileName: {
    fontSize: 12,
    fontWeight: "800",
    color: "#285B40",
  },
  switchText: {
    fontSize: 10,
    color: "#8B8173",
    marginTop: 2,
  },
  heroCard: {
    backgroundColor: "#DFF0DC",
    borderRadius: 26,
    padding: 21,
    marginBottom: 30,
    overflow: "hidden",
  },
  heroEyebrow: {
    color: "#58815D",
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 1.5,
    marginBottom: 9,
  },
  heroTitle: {
    color: "#285B40",
    fontSize: 27,
    lineHeight: 34,
    fontWeight: "900",
    maxWidth: 280,
  },
  heroDescription: {
    color: "#58715B",
    fontSize: 13,
    lineHeight: 21,
    marginTop: 9,
    maxWidth: 290,
  },
  trainIllustration: {
    height: 105,
    justifyContent: "center",
    alignItems: "center",
    marginTop: 5,
  },
  trainEmoji: {
    fontSize: 75,
  },
  cloudEmoji: {
    position: "absolute",
    top: 5,
    right: 20,
    fontSize: 30,
  },
  starEmoji: {
    position: "absolute",
    left: 30,
    top: 20,
    fontSize: 24,
  },
  startButton: {
    backgroundColor: "#397653",
    borderRadius: 16,
    paddingVertical: 15,
    flexDirection: "row",
    justifyContent: "center",
    alignItems: "center",
    marginTop: 8,
    elevation: 2,
  },
  startButtonText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "800",
  },
  buttonArrow: {
    color: "#FFFFFF",
    fontSize: 19,
    fontWeight: "800",
  },
  mapSection: {
    marginBottom: 30,
  },
  sectionTitle: {
    color: "#285B40",
    fontSize: 21,
    fontWeight: "900",
    marginBottom: 5,
  },
  sectionSubtitle: {
    color: "#82796B",
    fontSize: 13,
    marginBottom: 15,
  },
  adventureBook: {
    marginBottom: 15,
  },
  featureGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
  },
  featureCard: {
    width: "48%",
    backgroundColor: "#FFFFFF",
    borderRadius: 20,
    padding: 16,
    marginBottom: 13,
    borderWidth: 1,
    borderColor: "#F0E7D8",
    minHeight: 135,
  },
  featureEmoji: {
    fontSize: 30,
    marginBottom: 10,
  },
  featureTitle: {
    fontSize: 14,
    fontWeight: "800",
    color: "#285B40",
  },
  featureDescription: {
    fontSize: 11,
    lineHeight: 16,
    color: "#82796B",
    marginTop: 5,
  },
  footer: {
    textAlign: "center",
    color: "#A69A88",
    fontSize: 11,
    marginTop: 12,
  },
});
