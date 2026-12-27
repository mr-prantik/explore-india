import { useEffect, useRef } from "react";
import {
  Alert,
  Animated,
  Pressable,
  StatusBar,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

export default function HomeScreen() {
  const fadeAnim = useRef(new Animated.Value(0)).current;
  const slideAnim = useRef(new Animated.Value(24)).current;

  useEffect(() => {
    Animated.parallel([
      Animated.timing(fadeAnim, {
        toValue: 1,
        duration: 900,
        useNativeDriver: true,
      }),
      Animated.spring(slideAnim, {
        toValue: 0,
        speed: 1.5,
        bounciness: 5,
        useNativeDriver: true,
      }),
    ]).start();
  }, [fadeAnim, slideAnim]);

  const showNextStep = (screen: string) => {
    Alert.alert(
      "Coming up next!",
      `${screen} will be available in the next development step.`,
    );
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="dark-content" backgroundColor="#FFF8EC" />

      <View style={styles.container}>
        <Animated.View
          style={[
            styles.content,
            {
              opacity: fadeAnim,
              transform: [{ translateY: slideAnim }],
            },
          ]}
        >
          <View style={styles.topLabel}>
            <Text style={styles.topLabelText}>✦ LEARN • PLAY • EXPLORE ✦</Text>
          </View>

          <Text style={styles.title}>Explore India</Text>

          <Text style={styles.subtitle}>
            A little adventure across a wonderful country!
          </Text>

          <View style={styles.illustration}>
            <View style={styles.sun}>
              <Text style={styles.sunText}>☀</Text>
            </View>

            <Text style={[styles.cloud, styles.cloudOne]}>☁</Text>
            <Text style={[styles.cloud, styles.cloudTwo]}>☁</Text>

            <View style={[styles.hill, styles.hillBack]} />
            <View style={[styles.hill, styles.hillFront]} />

            <View style={styles.train}>
              <View style={styles.smoke}>
                <Text style={styles.smokeText}>● ●</Text>
              </View>

              <View style={styles.engine}>
                <View style={styles.engineWindow}>
                  <Text style={styles.windowText}>✦</Text>
                </View>
                <View style={styles.engineFront} />
                <View style={styles.engineBase} />
              </View>

              <View style={styles.coach}>
                <View style={styles.coachWindow}>
                  <Text style={styles.windowText}>★</Text>
                </View>
                <View style={styles.coachWindow}>
                  <Text style={styles.windowText}>★</Text>
                </View>
              </View>

              <View style={[styles.wheel, styles.wheelOne]} />
              <View style={[styles.wheel, styles.wheelTwo]} />
              <View style={[styles.wheel, styles.wheelThree]} />
            </View>

            <View style={styles.track}>
              <View style={styles.trackLine} />

              <View style={styles.trackSleepers}>
                {Array.from({ length: 9 }).map((_, index) => (
                  <View key={index} style={styles.sleeper} />
                ))}
              </View>
            </View>

            <View style={styles.explorer}>
              <Text style={styles.explorerEmoji}>🧒</Text>
              <View style={styles.explorerLabel}>
                <Text style={styles.explorerLabelText}>Your explorer!</Text>
              </View>
            </View>

            <Text style={[styles.star, styles.starOne]}>✦</Text>
            <Text style={[styles.star, styles.starTwo]}>✧</Text>
            <Text style={[styles.star, styles.starThree]}>✦</Text>
          </View>

          <View style={styles.message}>
            <Text style={styles.messageTitle}>Ready for a journey?</Text>

            <Text style={styles.messageText}>
              Discover amazing places, colourful festivals, delicious food and
              stories from every corner of India.
            </Text>
          </View>

          <Pressable
            style={({ pressed }) => [
              styles.primaryButton,
              pressed && styles.buttonPressed,
            ]}
            onPress={() => showNextStep("Parent sign-up")}
          >
            <Text style={styles.primaryButtonText}>Start Adventure →</Text>
          </Pressable>

          <View style={styles.loginRow}>
            <Text style={styles.loginText}>Already have an account?</Text>

            <Pressable onPress={() => showNextStep("Parent login")}>
              <Text style={styles.loginLink}> Log in</Text>
            </Pressable>
          </View>

          <Text style={styles.parentNote}>
            Grown-ups, your adventure starts here.
          </Text>
        </Animated.View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#FFF8EC",
  },
  container: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 24,
  },
  content: {
    width: "100%",
    maxWidth: 460,
    alignItems: "center",
  },
  topLabel: {
    backgroundColor: "#FCE8C8",
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 30,
    marginBottom: 12,
  },
  topLabelText: {
    color: "#A35D32",
    fontSize: 10,
    fontWeight: "800",
    letterSpacing: 1.2,
  },
  title: {
    color: "#263D35",
    fontSize: 38,
    fontWeight: "900",
    letterSpacing: -1.5,
    textAlign: "center",
  },
  subtitle: {
    color: "#806C58",
    fontSize: 14,
    textAlign: "center",
    marginTop: 8,
  },
  illustration: {
    width: "100%",
    height: 260,
    marginTop: 12,
    overflow: "hidden",
    backgroundColor: "#EAF4E8",
    borderRadius: 28,
    position: "relative",
  },
  sun: {
    position: "absolute",
    top: 20,
    right: 28,
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: "#FFD778",
    alignItems: "center",
    justifyContent: "center",
  },
  sunText: {
    fontSize: 28,
    color: "#E89B36",
  },
  cloud: {
    position: "absolute",
    color: "#FFFFFF",
    fontSize: 36,
  },
  cloudOne: {
    top: 35,
    left: 30,
  },
  cloudTwo: {
    top: 75,
    right: 100,
    fontSize: 26,
  },
  hill: {
    position: "absolute",
    bottom: 65,
    width: 260,
    height: 130,
    borderRadius: 130,
  },
  hillBack: {
    left: -65,
    backgroundColor: "#B9D9A7",
  },
  hillFront: {
    right: -75,
    bottom: 45,
    backgroundColor: "#9BCB91",
  },
  train: {
    position: "absolute",
    left: "17%",
    bottom: 83,
    flexDirection: "row",
    alignItems: "flex-end",
  },
  engine: {
    width: 76,
    height: 76,
    backgroundColor: "#E66C4D",
    borderTopLeftRadius: 14,
    borderTopRightRadius: 14,
    borderBottomLeftRadius: 8,
    justifyContent: "center",
    alignItems: "center",
  },
  engineWindow: {
    width: 30,
    height: 27,
    borderRadius: 8,
    backgroundColor: "#FFE3A3",
    alignItems: "center",
    justifyContent: "center",
  },
  windowText: {
    color: "#A65D31",
    fontSize: 16,
    fontWeight: "900",
  },
  engineFront: {
    position: "absolute",
    right: -14,
    bottom: 5,
    width: 20,
    height: 28,
    backgroundColor: "#D9533F",
    borderTopRightRadius: 8,
  },
  engineBase: {
    position: "absolute",
    bottom: -7,
    left: -5,
    width: 86,
    height: 12,
    borderRadius: 6,
    backgroundColor: "#45534A",
  },
  coach: {
    width: 105,
    height: 60,
    marginLeft: 8,
    backgroundColor: "#E8B94F",
    borderTopLeftRadius: 12,
    borderTopRightRadius: 12,
    flexDirection: "row",
    justifyContent: "space-evenly",
    alignItems: "center",
  },
  coachWindow: {
    width: 30,
    height: 27,
    borderRadius: 7,
    backgroundColor: "#FFF0C5",
    alignItems: "center",
    justifyContent: "center",
  },
  wheel: {
    position: "absolute",
    bottom: -17,
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: "#35443B",
    borderWidth: 5,
    borderColor: "#D9D7C7",
  },
  wheelOne: {
    left: 12,
  },
  wheelTwo: {
    left: 55,
  },
  wheelThree: {
    left: 120,
  },
  smoke: {
    position: "absolute",
    top: -27,
    left: 5,
  },
  smokeText: {
    color: "#FFFFFF",
    fontSize: 16,
  },
  track: {
    position: "absolute",
    bottom: 42,
    left: 0,
    right: 0,
    height: 22,
    justifyContent: "center",
  },
  trackLine: {
    height: 5,
    backgroundColor: "#927A60",
  },
  trackSleepers: {
    position: "absolute",
    left: 8,
    right: 8,
    flexDirection: "row",
    justifyContent: "space-between",
  },
  sleeper: {
    width: 8,
    height: 20,
    borderRadius: 3,
    backgroundColor: "#755D48",
  },
  explorer: {
    position: "absolute",
    bottom: 30,
    right: 18,
    alignItems: "center",
  },
  explorerEmoji: {
    fontSize: 48,
  },
  explorerLabel: {
    backgroundColor: "#FFFFFF",
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 12,
    marginTop: -3,
  },
  explorerLabelText: {
    color: "#526B4E",
    fontSize: 10,
    fontWeight: "800",
  },
  star: {
    position: "absolute",
    color: "#E5A73D",
    fontSize: 24,
  },
  starOne: {
    top: 105,
    left: 35,
  },
  starTwo: {
    top: 145,
    right: 35,
  },
  starThree: {
    top: 25,
    left: "48%",
  },
  message: {
    alignItems: "center",
    marginTop: 14,
    marginBottom: 18,
  },
  messageTitle: {
    color: "#344B3C",
    fontSize: 19,
    fontWeight: "800",
  },
  messageText: {
    color: "#806C58",
    fontSize: 13,
    lineHeight: 20,
    textAlign: "center",
    marginTop: 7,
    paddingHorizontal: 8,
  },
  primaryButton: {
    width: "100%",
    backgroundColor: "#E66C4D",
    paddingVertical: 17,
    borderRadius: 18,
    alignItems: "center",
    elevation: 3,
    shadowColor: "#A94E37",
    shadowOpacity: 0.18,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 4 },
  },
  primaryButtonText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "800",
  },
  buttonPressed: {
    opacity: 0.82,
    transform: [{ scale: 0.98 }],
  },
  loginRow: {
    flexDirection: "row",
    alignItems: "center",
    marginTop: 17,
  },
  loginText: {
    color: "#806C58",
    fontSize: 13,
  },
  loginLink: {
    color: "#C75C40",
    fontSize: 13,
    fontWeight: "800",
  },
  parentNote: {
    color: "#A3937F",
    fontSize: 11,
    marginTop: 20,
  },
});
