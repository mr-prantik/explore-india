import { router } from "expo-router";
import { useState } from "react";
import {
    ActivityIndicator,
    Alert,
    KeyboardAvoidingView,
    Platform,
    ScrollView,
    StyleSheet,
    Text,
    TextInput,
    TouchableOpacity,
    View,
} from "react-native";
import { apiRequest } from "../services/api";

interface RegisterResponse {
  message: string;
}

export default function SignupScreen() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState("");

  const handleSignup = async () => {
    const normalizedEmail = email.trim().toLowerCase();

    if (!normalizedEmail || !password || !confirmPassword) {
      Alert.alert("Missing information", "Please complete all fields.");
      return;
    }

    if (password.length < 8) {
      Alert.alert(
        "Weak password",
        "Your password must contain at least 8 characters.",
      );
      return;
    }

    if (password !== confirmPassword) {
      Alert.alert("Password mismatch", "Your passwords do not match.");
      return;
    }

    try {
      setLoading(true);
      setSuccessMessage("");

      const result = await apiRequest<RegisterResponse>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          email: normalizedEmail,
          password,
        }),
      });

      setSuccessMessage(
        result.message || "Your account has been created successfully.",
      );

      setPassword("");
      setConfirmPassword("");
    } catch (error) {
      Alert.alert(
        "Signup failed",
        error instanceof Error
          ? error.message
          : "Something went wrong. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
      >
        <TouchableOpacity
          style={styles.backButton}
          onPress={() => router.back()}
        >
          <Text style={styles.backText}>← Back</Text>
        </TouchableOpacity>

        <View style={styles.header}>
          <Text style={styles.emoji}>🚂</Text>
          <Text style={styles.title}>Explore India</Text>
          <Text style={styles.subtitle}>
            Every great adventure begins with you!
          </Text>
        </View>

        <View style={styles.card}>
          <Text style={styles.heading}>Parent Signup</Text>
          <Text style={styles.description}>
            Create your parent account to begin your child's adventure across
            India.
          </Text>

          {successMessage ? (
            <View style={styles.successBox}>
              <Text style={styles.successTitle}>
                Account created successfully!
              </Text>
              <Text style={styles.successText}>{successMessage}</Text>
              <Text style={styles.successText}>
                Please verify your email address before logging in. Check your
                email for the verification link.
              </Text>
            </View>
          ) : (
            <>
              <Text style={styles.label}>Parent Email</Text>
              <TextInput
                style={styles.input}
                placeholder="Enter your email address"
                placeholderTextColor="#999"
                keyboardType="email-address"
                autoCapitalize="none"
                autoCorrect={false}
                value={email}
                onChangeText={setEmail}
              />

              <Text style={styles.label}>Password</Text>
              <TextInput
                style={styles.input}
                placeholder="Create a password"
                placeholderTextColor="#999"
                secureTextEntry
                autoCapitalize="none"
                value={password}
                onChangeText={setPassword}
              />

              <Text style={styles.label}>Confirm Password</Text>
              <TextInput
                style={styles.input}
                placeholder="Re-enter your password"
                placeholderTextColor="#999"
                secureTextEntry
                autoCapitalize="none"
                value={confirmPassword}
                onChangeText={setConfirmPassword}
              />

              <TouchableOpacity
                style={[styles.signupButton, loading && styles.disabledButton]}
                onPress={handleSignup}
                disabled={loading}
              >
                {loading ? (
                  <ActivityIndicator color="#FFFFFF" />
                ) : (
                  <Text style={styles.signupButtonText}>
                    Create Parent Account
                  </Text>
                )}
              </TouchableOpacity>
            </>
          )}

          {successMessage ? (
            <TouchableOpacity
              style={styles.secondaryButton}
              onPress={() => {
                setSuccessMessage("");
                router.replace("/login");
              }}
            >
              <Text style={styles.secondaryButtonText}>Continue to Login</Text>
            </TouchableOpacity>
          ) : null}

          <Text style={styles.footer}>
            Your child's adventure starts here. 🌟
          </Text>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#FFF8EC",
  },
  scrollContent: {
    flexGrow: 1,
    padding: 24,
    justifyContent: "center",
  },
  backButton: {
    alignSelf: "flex-start",
    marginBottom: 20,
    paddingVertical: 8,
  },
  backText: {
    color: "#397653",
    fontSize: 16,
    fontWeight: "600",
  },
  header: {
    alignItems: "center",
    marginBottom: 28,
  },
  emoji: {
    fontSize: 55,
    marginBottom: 8,
  },
  title: {
    fontSize: 30,
    fontWeight: "800",
    color: "#285C42",
  },
  subtitle: {
    color: "#7D725F",
    fontSize: 14,
    marginTop: 8,
    textAlign: "center",
  },
  card: {
    backgroundColor: "#FFFFFF",
    borderRadius: 24,
    padding: 24,
    elevation: 4,
    shadowColor: "#000",
    shadowOpacity: 0.08,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
  },
  heading: {
    fontSize: 25,
    fontWeight: "800",
    color: "#285C42",
    marginBottom: 8,
  },
  description: {
    fontSize: 14,
    color: "#777",
    lineHeight: 21,
    marginBottom: 24,
  },
  label: {
    fontSize: 14,
    fontWeight: "700",
    color: "#444",
    marginBottom: 8,
    marginTop: 14,
  },
  input: {
    backgroundColor: "#FFF9F0",
    borderWidth: 1,
    borderColor: "#E9DFC9",
    borderRadius: 12,
    paddingHorizontal: 15,
    paddingVertical: 14,
    fontSize: 15,
    color: "#333",
  },
  signupButton: {
    backgroundColor: "#397653",
    paddingVertical: 16,
    borderRadius: 14,
    alignItems: "center",
    marginTop: 28,
  },
  disabledButton: {
    opacity: 0.6,
  },
  signupButtonText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "700",
  },
  successBox: {
    backgroundColor: "#EFF8F0",
    borderRadius: 14,
    padding: 16,
    marginVertical: 12,
  },
  successTitle: {
    color: "#286B43",
    fontSize: 17,
    fontWeight: "800",
    marginBottom: 10,
  },
  successText: {
    color: "#45664E",
    fontSize: 14,
    lineHeight: 21,
    marginBottom: 8,
  },
  secondaryButton: {
    backgroundColor: "#E9A23B",
    paddingVertical: 15,
    borderRadius: 14,
    alignItems: "center",
    marginTop: 20,
  },
  secondaryButtonText: {
    color: "#FFFFFF",
    fontWeight: "700",
    fontSize: 15,
  },
  footer: {
    textAlign: "center",
    color: "#999",
    fontSize: 12,
    marginTop: 24,
  },
});
