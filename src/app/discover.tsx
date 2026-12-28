import { router, useLocalSearchParams } from "expo-router";
import {
    Pressable,
    SafeAreaView,
    ScrollView,
    StyleSheet,
    Text,
    View,
} from "react-native";

const DISCOVERIES: Record<
  string,
  { emoji: string; title: string; subtitle: string }[]
> = {
  "West Bengal": [
    {
      emoji: "🍛",
      title: "Food & Flavours",
      subtitle: "Discover Bengali food",
    },
    {
      emoji: "💃",
      title: "Dance & Music",
      subtitle: "Explore Baul and folk music",
    },
    {
      emoji: "🎉",
      title: "Festivals",
      subtitle: "Celebrate Durga Puja and more",
    },
    {
      emoji: "🐅",
      title: "Nature & Wildlife",
      subtitle: "Meet the Royal Bengal Tiger",
    },
    {
      emoji: "🏛️",
      title: "History & Places",
      subtitle: "Explore the land of stories",
    },
    {
      emoji: "🎨",
      title: "Art & Crafts",
      subtitle: "Discover beautiful traditions",
    },
  ],
  Rajasthan: [
    {
      emoji: "🍛",
      title: "Food & Flavours",
      subtitle: "Taste Rajasthani cuisine",
    },
    {
      emoji: "💃",
      title: "Dance & Music",
      subtitle: "Discover Ghoomar and folk music",
    },
    {
      emoji: "🎉",
      title: "Festivals",
      subtitle: "Explore colourful celebrations",
    },
    {
      emoji: "🐪",
      title: "Nature & Wildlife",
      subtitle: "Discover desert wildlife",
    },
    {
      emoji: "🏰",
      title: "History & Places",
      subtitle: "Visit magnificent forts",
    },
    {
      emoji: "🎨",
      title: "Art & Crafts",
      subtitle: "Explore traditional crafts",
    },
  ],
  Kerala: [
    {
      emoji: "🍛",
      title: "Food & Flavours",
      subtitle: "Discover Kerala cuisine",
    },
    {
      emoji: "💃",
      title: "Dance & Music",
      subtitle: "Meet Kathakali and more",
    },
    { emoji: "🎉", title: "Festivals", subtitle: "Celebrate Onam and more" },
    {
      emoji: "🐘",
      title: "Nature & Wildlife",
      subtitle: "Explore green forests",
    },
    {
      emoji: "🏛️",
      title: "History & Places",
      subtitle: "Discover beautiful backwaters",
    },
    { emoji: "🎨", title: "Art & Crafts", subtitle: "Explore Kerala's art" },
  ],
};

export default function DiscoverScreen() {
  const { state } = useLocalSearchParams<{ state: string }>();

  const categories = state ? DISCOVERIES[state] : undefined;

  if (!categories) {
    return (
      <SafeAreaView style={styles.container}>
        <Text style={styles.title}>Destination not found</Text>
        <Pressable
          style={styles.backButton}
          onPress={() => router.replace("/explore")}
        >
          <Text style={styles.backButtonText}>Back to Explore</Text>
        </Pressable>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
      >
        <Pressable
          style={styles.backLink}
          onPress={() =>
            router.replace({
              pathname: "/arrival",
              params: { state },
            })
          }
        >
          <Text style={styles.backLinkText}>← Back to arrival</Text>
        </Pressable>

        <View style={styles.header}>
          <Text style={styles.train}>🚂</Text>
          <Text style={styles.eyebrow}>YOUR DISCOVERY ADVENTURE</Text>
          <Text style={styles.title}>Explore {state}!</Text>
          <Text style={styles.subtitle}>
            Choose something exciting to discover today.
          </Text>
        </View>

        {/* Six discovery categories */}
        <View style={styles.categoryGrid}>
          {categories.map((category, index) => (
            <Pressable
              key={category.title}
              style={[
                styles.categoryCard,
                index % 2 === 0 ? styles.leftCard : styles.rightCard,
              ]}
              onPress={() =>
                router.push({
                  pathname: "/story",
                  params: {
                    state,
                    category: category.title,
                  },
                })
              }
            >
              <Text style={styles.categoryEmoji}>{category.emoji}</Text>
              <Text style={styles.categoryTitle}>{category.title}</Text>
              <Text style={styles.categorySubtitle}>{category.subtitle}</Text>
              <Text style={styles.exploreLabel}>Explore →</Text>
            </Pressable>
          ))}
        </View>

        {/* Final state-wide quiz card */}
        <Pressable
          style={styles.quizCard}
          onPress={() =>
            router.push({
              pathname: "/quiz",
              params: { state },
            })
          }
        >
          <View style={styles.quizTop}>
            <Text style={styles.quizEmoji}>🏆</Text>
            <View style={styles.quizBadge}>
              <Text style={styles.quizBadgeText}>FINAL CHALLENGE</Text>
            </View>
          </View>

          <Text style={styles.quizTitle}>Quiz Time!</Text>
          <Text style={styles.quizSubtitle}>
            Ready to test what you've discovered about {state}?
          </Text>
          <View style={styles.quizButton}>
            <Text style={styles.quizButtonText}>Start the Quiz →</Text>
          </View>
        </Pressable>

        <View style={styles.tipCard}>
          <Text style={styles.tipEmoji}>✨</Text>
          <Text style={styles.tipText}>
            Explore all the discoveries and then take the final quiz to become a{" "}
            {state} champion!
          </Text>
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
  scrollContent: {
    padding: 20,
    paddingBottom: 35,
  },
  backLink: {
    alignSelf: "flex-start",
    paddingVertical: 10,
  },
  backLinkText: {
    color: "#397653",
    fontSize: 14,
    fontWeight: "700",
  },
  header: {
    alignItems: "center",
    marginTop: 15,
    marginBottom: 25,
  },
  train: {
    fontSize: 65,
  },
  eyebrow: {
    fontSize: 10,
    fontWeight: "900",
    color: "#D68A42",
    letterSpacing: 2,
    marginTop: 12,
  },
  title: {
    fontSize: 28,
    fontWeight: "900",
    color: "#285B40",
    textAlign: "center",
    marginTop: 8,
  },
  subtitle: {
    color: "#82796B",
    fontSize: 13,
    textAlign: "center",
    marginTop: 8,
  },
  categoryGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
  },
  categoryCard: {
    width: "48%",
    backgroundColor: "#FFFFFF",
    borderRadius: 22,
    padding: 15,
    marginBottom: 14,
    borderWidth: 1,
    borderColor: "#EFE5D5",
    minHeight: 175,
  },
  leftCard: {
    backgroundColor: "#FCE9D5",
  },
  rightCard: {
    backgroundColor: "#E4F1DF",
  },
  categoryEmoji: {
    fontSize: 35,
    marginBottom: 12,
  },
  categoryTitle: {
    fontSize: 15,
    fontWeight: "900",
    color: "#285B40",
  },
  categorySubtitle: {
    fontSize: 11,
    lineHeight: 16,
    color: "#746D60",
    marginTop: 6,
  },
  exploreLabel: {
    fontSize: 12,
    fontWeight: "800",
    color: "#397653",
    marginTop: 12,
  },
  quizCard: {
    backgroundColor: "#FBE5B9",
    borderRadius: 24,
    padding: 20,
    marginTop: 8,
    marginBottom: 14,
    borderWidth: 2,
    borderColor: "#E8BD70",
  },
  quizTop: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  quizEmoji: {
    fontSize: 43,
  },
  quizBadge: {
    backgroundColor: "#FFF7E8",
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 20,
  },
  quizBadgeText: {
    color: "#A66B28",
    fontSize: 9,
    fontWeight: "900",
    letterSpacing: 1,
  },
  quizTitle: {
    fontSize: 23,
    fontWeight: "900",
    color: "#87531F",
    marginTop: 12,
  },
  quizSubtitle: {
    fontSize: 12,
    lineHeight: 19,
    color: "#76562E",
    marginTop: 7,
  },
  quizButton: {
    alignSelf: "flex-start",
    backgroundColor: "#397653",
    paddingHorizontal: 18,
    paddingVertical: 12,
    borderRadius: 15,
    marginTop: 16,
  },
  quizButtonText: {
    color: "#FFFFFF",
    fontSize: 12,
    fontWeight: "900",
  },
  tipCard: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#FFF0D9",
    borderRadius: 18,
    padding: 16,
    marginTop: 5,
  },
  tipEmoji: {
    fontSize: 25,
    marginRight: 12,
  },
  tipText: {
    flex: 1,
    fontSize: 12,
    lineHeight: 19,
    color: "#76562E",
    fontWeight: "600",
  },
  backButton: {
    backgroundColor: "#397653",
    padding: 15,
    borderRadius: 14,
    margin: 20,
  },
  backButtonText: {
    color: "#FFFFFF",
    fontWeight: "800",
    textAlign: "center",
  },
});
