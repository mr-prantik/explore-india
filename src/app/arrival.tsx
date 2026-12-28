import { router, useLocalSearchParams } from "expo-router";
import { Pressable, SafeAreaView, StyleSheet, Text, View } from "react-native";

const DESTINATIONS: Record<
  string,
  { emoji: string; greeting: string; description: string }
> = {
  "West Bengal": {
    emoji: "🐯",
    greeting: "Welcome to West Bengal!",
    description:
      "Discover beautiful rivers, green forests, colourful festivals and fascinating stories.",
  },
  Rajasthan: {
    emoji: "🏰",
    greeting: "Welcome to Rajasthan!",
    description:
      "Explore magnificent forts, golden deserts, traditional art and royal stories.",
  },
  Kerala: {
    emoji: "🐘",
    greeting: "Welcome to Kerala!",
    description:
      "Discover peaceful backwaters, beautiful greenery, wildlife and vibrant traditions.",
  },
};

export default function ArrivalScreen() {
  const { state } = useLocalSearchParams<{ state: string }>();

  const destination = state ? DESTINATIONS[state] : undefined;

  if (!destination) {
    return (
      <SafeAreaView style={styles.container}>
        <Text style={styles.title}>Destination not found</Text>
        <Pressable
          style={styles.button}
          onPress={() => router.replace("/explore")}
        >
          <Text style={styles.buttonText}>Back to Explore</Text>
        </Pressable>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.content}>
        <Text style={styles.eyebrow}>YOUR TRAIN HAS ARRIVED!</Text>

        <Text style={styles.train}>🚂</Text>

        <Text style={styles.arrivalText}>CHOO CHOO!</Text>

        <Text style={styles.destinationEmoji}>{destination.emoji}</Text>

        <Text style={styles.title}>{destination.greeting}</Text>

        <Text style={styles.description}>{destination.description}</Text>

        <View style={styles.welcomeCard}>
          <Text style={styles.welcomeEmoji}>✨ 🌈 ✨</Text>
          <Text style={styles.welcomeText}>
            A wonderful adventure is waiting for you!
          </Text>
        </View>

        <Pressable
          style={styles.button}
          onPress={() =>
            router.push({
              pathname: "/discover",
              params: { state },
            })
          }
        >
          <Text style={styles.buttonText}>Discover {state} →</Text>
        </Pressable>

        <Pressable
          style={styles.backButton}
          onPress={() => router.replace("/explore")}
        >
          <Text style={styles.backButtonText}>← Back to India Map</Text>
        </Pressable>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#FFF8EC",
  },
  content: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
  },
  eyebrow: {
    color: "#397653",
    fontSize: 12,
    fontWeight: "900",
    letterSpacing: 2,
  },
  train: {
    fontSize: 85,
    marginTop: 20,
  },
  arrivalText: {
    fontSize: 17,
    fontWeight: "900",
    color: "#D68A42",
    letterSpacing: 3,
    marginTop: 8,
  },
  destinationEmoji: {
    fontSize: 65,
    marginTop: 22,
  },
  title: {
    fontSize: 27,
    fontWeight: "900",
    color: "#285B40",
    textAlign: "center",
    marginTop: 15,
  },
  description: {
    color: "#746D60",
    fontSize: 15,
    lineHeight: 24,
    textAlign: "center",
    marginTop: 12,
  },
  welcomeCard: {
    backgroundColor: "#E4F1DF",
    borderRadius: 22,
    padding: 20,
    width: "100%",
    alignItems: "center",
    marginTop: 30,
  },
  welcomeEmoji: {
    fontSize: 28,
  },
  welcomeText: {
    color: "#285B40",
    fontSize: 15,
    fontWeight: "700",
    textAlign: "center",
    marginTop: 10,
  },
  button: {
    backgroundColor: "#397653",
    paddingVertical: 16,
    paddingHorizontal: 25,
    borderRadius: 16,
    width: "100%",
    alignItems: "center",
    marginTop: 28,
  },
  buttonText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "800",
  },
  backButton: {
    padding: 15,
    marginTop: 8,
  },
  backButtonText: {
    color: "#397653",
    fontWeight: "700",
    fontSize: 14,
  },
});
