import { router, useLocalSearchParams } from "expo-router";
import {
    Pressable,
    SafeAreaView,
    ScrollView,
    StyleSheet,
    Text,
    View,
} from "react-native";

interface Story {
  title: string;
  emoji: string;
  introduction: string;
  fact: string;
}

const STORIES: Record<string, Record<string, Story>> = {
  "West Bengal": {
    "Food & Flavours": {
      title: "A Taste of Bengal",
      emoji: "🍚",
      introduction:
        "Namaste, little explorer! Welcome to West Bengal. Rice and fish are important parts of many Bengali meals. Families also enjoy delicious vegetables, lentils and wonderful sweets.",
      fact: "Did you know? West Bengal is famous for sweets such as Rosogolla and Sandesh!",
    },
    "Dance & Music": {
      title: "The Music of Bengal",
      emoji: "🎵",
      introduction:
        "Let's listen to the sounds of Bengal! Baul musicians travel and sing songs about life, nature and humanity. Their music is a special part of Bengal's cultural heritage.",
      fact: "Baul music is recognised by UNESCO as an important cultural tradition.",
    },
    Festivals: {
      title: "The Festival of Joy",
      emoji: "🎉",
      introduction:
        "West Bengal celebrates many festivals. Durga Puja is one of its best-known celebrations, with beautiful decorations, art, music and community gatherings.",
      fact: "Durga Puja in Kolkata is recognised by UNESCO as intangible cultural heritage.",
    },
    "Nature & Wildlife": {
      title: "Home of the Royal Bengal Tiger",
      emoji: "🐅",
      introduction:
        "Let's explore the Sundarbans! This special region has mangrove forests, winding rivers and amazing wildlife. It is home to the Royal Bengal Tiger.",
      fact: "The Sundarbans is one of the world's largest mangrove forest regions.",
    },
    "History & Places": {
      title: "Stories of Kolkata",
      emoji: "🏛️",
      introduction:
        "Kolkata is a city filled with history, books, art and beautiful buildings. The Howrah Bridge is one of its famous landmarks.",
      fact: "The Howrah Bridge crosses the Hooghly River.",
    },
    "Art & Crafts": {
      title: "The Art of Bengal",
      emoji: "🎨",
      introduction:
        "Artists in Bengal create beautiful paintings, clay figures, textiles and handmade crafts. Every artwork can tell a story!",
      fact: "Terracotta art is an important part of Bengal's craft heritage.",
    },
  },

  Rajasthan: {
    "Food & Flavours": {
      title: "A Royal Rajasthani Feast",
      emoji: "🍛",
      introduction:
        "Welcome to Rajasthan! This colourful state has many delicious dishes. Dal Baati Churma is a famous traditional meal enjoyed by many people.",
      fact: "Dal Baati Churma is one of Rajasthan's best-known dishes.",
    },
    "Dance & Music": {
      title: "The Dance of Rajasthan",
      emoji: "💃",
      introduction:
        "Let's dance! Ghoomar is a traditional Rajasthani folk dance. Dancers move gracefully in colourful, swirling outfits.",
      fact: "Ghoomar is traditionally performed during celebrations.",
    },
    Festivals: {
      title: "Colourful Rajasthan",
      emoji: "🎉",
      introduction:
        "Rajasthan celebrates many lively festivals. The Pushkar Fair brings together people, animals, crafts and cultural activities.",
      fact: "Pushkar is also known for its sacred lake and temples.",
    },
    "Nature & Wildlife": {
      title: "Life in the Desert",
      emoji: "🐪",
      introduction:
        "The Thar Desert is a special part of Rajasthan. Many plants and animals have adapted to its dry climate.",
      fact: "The camel is often called the ship of the desert.",
    },
    "History & Places": {
      title: "The Land of Forts",
      emoji: "🏰",
      introduction:
        "Rajasthan has magnificent forts and palaces. The beautiful Amber Fort near Jaipur tells stories of the region's past.",
      fact: "Amber Fort is recognised as part of the UNESCO World Heritage Site Hill Forts of Rajasthan.",
    },
    "Art & Crafts": {
      title: "Colours and Crafts",
      emoji: "🎨",
      introduction:
        "Rajasthan is famous for colourful textiles, block printing, pottery and miniature paintings. Skilled artists pass their traditions from generation to generation.",
      fact: "Jaipur is especially well known for traditional block printing.",
    },
  },

  Kerala: {
    "Food & Flavours": {
      title: "A Taste of Kerala",
      emoji: "🥥",
      introduction:
        "Kerala has delicious food! Coconut, rice, spices and vegetables are used in many traditional dishes. Different communities have their own food traditions.",
      fact: "Kerala is famous for its spices, including pepper and cardamom.",
    },
    "Dance & Music": {
      title: "The Magic of Kathakali",
      emoji: "🎭",
      introduction:
        "Kathakali is a traditional performance art from Kerala. Performers use colourful costumes, expressive faces and hand gestures to tell stories.",
      fact: "Kathakali performances often tell stories from Indian epics.",
    },
    Festivals: {
      title: "The Joy of Onam",
      emoji: "🌼",
      introduction:
        "Onam is a major festival celebrated in Kerala. People decorate their homes with flower patterns called Pookalam and enjoy special meals.",
      fact: "Onam celebrations include traditional games, songs and boat races in some communities.",
    },
    "Nature & Wildlife": {
      title: "Green Kerala",
      emoji: "🐘",
      introduction:
        "Kerala has green forests, hills, rivers and backwaters. Many kinds of birds and animals live in its rich natural habitats.",
      fact: "The Western Ghats are an important biodiversity hotspot.",
    },
    "History & Places": {
      title: "The Backwaters of Kerala",
      emoji: "🚣",
      introduction:
        "Kerala is known for its beautiful network of lakes, canals and lagoons. Boats travel through these peaceful waterways.",
      fact: "Alappuzha is a well-known backwater destination.",
    },
    "Art & Crafts": {
      title: "The Art of Kerala",
      emoji: "🎨",
      introduction:
        "Kerala has many beautiful art traditions, including mural painting, wood carving and traditional crafts.",
      fact: "Kerala mural paintings often feature colourful figures and stories from Indian traditions.",
    },
  },
};

export default function StoryScreen() {
  const { state, category } = useLocalSearchParams<{
    state: string;
    category: string;
  }>();

  const story = state && category ? STORIES[state]?.[category] : undefined;

  if (!story) {
    return (
      <SafeAreaView style={styles.container}>
        <Text style={styles.title}>Story not found</Text>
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
              pathname: "/discover",
              params: { state },
            })
          }
        >
          <Text style={styles.backLinkText}>← Back to discoveries</Text>
        </Pressable>

        <View style={styles.header}>
          <Text style={styles.stateLabel}>{state}</Text>
          <Text style={styles.categoryLabel}>{category}</Text>
        </View>

        <View style={styles.illustration}>
          <Text style={styles.storyEmoji}>{story.emoji}</Text>
          <Text style={styles.sparkles}>✨ ⭐ ✨</Text>
          <Text style={styles.trainEmoji}>🚂</Text>
        </View>

        <Text style={styles.title}>{story.title}</Text>

        <View style={styles.characterCard}>
          <Text style={styles.characterEmoji}>🧒</Text>
          <View style={styles.characterInfo}>
            <Text style={styles.characterName}>Little Explorer</Text>
            <Text style={styles.characterMessage}>
              Come on! Let's discover something wonderful!
            </Text>
          </View>
        </View>

        <View style={styles.storyCard}>
          <Text style={styles.cardHeading}>OUR LITTLE STORY 📖</Text>
          <Text style={styles.storyText}>{story.introduction}</Text>
        </View>

        <View style={styles.factCard}>
          <Text style={styles.factHeading}>DID YOU KNOW? 💡</Text>
          <Text style={styles.factText}>{story.fact}</Text>
        </View>

        <Pressable
          style={styles.backButton}
          onPress={() =>
            router.replace({
              pathname: "/discover",
              params: { state },
            })
          }
        >
          <Text style={styles.backButtonText}>← Explore More Discoveries</Text>
        </Pressable>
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
    paddingBottom: 40,
  },
  backLink: {
    paddingVertical: 10,
    alignSelf: "flex-start",
  },
  backLinkText: {
    color: "#397653",
    fontSize: 14,
    fontWeight: "800",
  },
  header: {
    alignItems: "center",
    marginTop: 12,
  },
  stateLabel: {
    color: "#397653",
    fontSize: 13,
    fontWeight: "900",
  },
  categoryLabel: {
    color: "#D68A42",
    fontSize: 11,
    fontWeight: "800",
    marginTop: 5,
  },
  illustration: {
    height: 190,
    backgroundColor: "#E4F1DF",
    borderRadius: 26,
    marginTop: 22,
    justifyContent: "center",
    alignItems: "center",
  },
  storyEmoji: {
    fontSize: 75,
  },
  sparkles: {
    fontSize: 22,
    marginTop: 5,
  },
  trainEmoji: {
    position: "absolute",
    right: 12,
    bottom: 8,
    fontSize: 35,
  },
  title: {
    fontSize: 26,
    color: "#285B40",
    fontWeight: "900",
    textAlign: "center",
    marginTop: 22,
    marginBottom: 18,
  },
  characterCard: {
    backgroundColor: "#FFF0D9",
    padding: 15,
    borderRadius: 20,
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    marginBottom: 16,
  },
  characterEmoji: {
    fontSize: 40,
  },
  characterInfo: {
    flex: 1,
  },
  characterName: {
    color: "#76562E",
    fontWeight: "900",
    fontSize: 14,
  },
  characterMessage: {
    color: "#76562E",
    fontSize: 12,
    lineHeight: 18,
    marginTop: 4,
  },
  storyCard: {
    backgroundColor: "#FFFFFF",
    padding: 19,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: "#EFE5D5",
    marginBottom: 15,
  },
  cardHeading: {
    color: "#397653",
    fontSize: 11,
    fontWeight: "900",
    letterSpacing: 1,
    marginBottom: 12,
  },
  storyText: {
    color: "#625B50",
    fontSize: 15,
    lineHeight: 25,
  },
  factCard: {
    backgroundColor: "#E4F1DF",
    padding: 18,
    borderRadius: 20,
    marginBottom: 15,
  },
  factHeading: {
    color: "#285B40",
    fontSize: 12,
    fontWeight: "900",
    marginBottom: 9,
  },
  factText: {
    color: "#526C52",
    fontSize: 14,
    lineHeight: 22,
  },
  backButton: {
    alignItems: "center",
    padding: 16,
  },
  backButtonText: {
    color: "#397653",
    fontSize: 13,
    fontWeight: "800",
  },
});
