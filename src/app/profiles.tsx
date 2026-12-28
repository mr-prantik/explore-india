import { router } from "expo-router";
import * as SecureStore from "expo-secure-store";
import { useCallback, useEffect, useState } from "react";
import {
    ActivityIndicator,
    Alert,
    Pressable,
    ScrollView,
    StyleSheet,
    Text,
    TextInput,
    View,
} from "react-native";
import { apiRequest } from "../services/api";

type ProfileSlot = "A" | "B";
type AgeBand = "4-6" | "7-8" | "9-10";

interface ChildProfile {
  id: string;
  profile_slot: ProfileSlot;
  nickname: string;
  age_band: AgeBand;
  avatar_appearance: string;
  outfit: string;
}

export default function ProfilesScreen() {
  const [profiles, setProfiles] = useState<ChildProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [selectedProfile, setSelectedProfile] = useState<ChildProfile | null>(
    null,
  );

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [nickname, setNickname] = useState("");
  const [ageBand, setAgeBand] = useState<AgeBand>("4-6");
  const [appearance, setAppearance] = useState("explorer");
  const [outfit, setOutfit] = useState("default");

  const loadProfiles = useCallback(async () => {
    try {
      setLoading(true);

      const result = await apiRequest<ChildProfile[]>("/api/child-profiles/");

      setProfiles(result);
    } catch (error) {
      Alert.alert(
        "Unable to load profiles",
        error instanceof Error ? error.message : "Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProfiles();
  }, [loadProfiles]);

  const getAvailableSlot = (): ProfileSlot | null => {
    if (!profiles.some((profile) => profile.profile_slot === "A")) {
      return "A";
    }

    if (!profiles.some((profile) => profile.profile_slot === "B")) {
      return "B";
    }

    return null;
  };

  const createProfile = async () => {
    const cleanNickname = nickname.trim();

    if (!cleanNickname) {
      Alert.alert("Nickname required", "Please enter a nickname.");
      return;
    }

    const slot = getAvailableSlot();

    if (!slot) {
      Alert.alert(
        "Profile limit reached",
        "Each parent account can have a maximum of two child profiles.",
      );
      return;
    }

    try {
      setSaving(true);

      const newProfile = await apiRequest<ChildProfile>(
        "/api/child-profiles/",
        {
          method: "POST",
          body: JSON.stringify({
            profile_slot: slot,
            nickname: cleanNickname,
            age_band: ageBand,
            avatar_appearance: appearance,
            outfit,
          }),
        },
      );

      setProfiles((current) => [...current, newProfile]);
      setShowCreateForm(false);
      setNickname("");

      Alert.alert(
        "Profile created!",
        `${newProfile.nickname}'s explorer profile is ready.`,
      );
    } catch (error) {
      Alert.alert(
        "Could not create profile",
        error instanceof Error ? error.message : "Please try again.",
      );
    } finally {
      setSaving(false);
    }
  };

  const continueAdventure = async () => {
    if (!selectedProfile) {
      Alert.alert("Choose an explorer", "Please select a child profile first.");
      return;
    }

    try {
      await SecureStore.setItemAsync(
        "explore_india_selected_profile",
        selectedProfile.id,
      );

      router.push("/explore");
    } catch {
      Alert.alert(
        "Unable to continue",
        "Please try selecting the profile again.",
      );
    }
  };

  const renderChoice = (
    label: string,
    value: string,
    currentValue: string,
    onSelect: (value: any) => void,
  ) => (
    <Pressable
      key={value}
      style={[styles.choice, currentValue === value && styles.choiceSelected]}
      onPress={() => onSelect(value)}
    >
      <Text
        style={[
          styles.choiceText,
          currentValue === value && styles.choiceTextSelected,
        ]}
      >
        {label}
      </Text>
    </Pressable>
  );

  const availableSlot = getAvailableSlot();

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.content}
      keyboardShouldPersistTaps="handled"
    >
      <Text style={styles.train}>🚂</Text>

      <Text style={styles.title}>Choose Your Explorer</Text>

      <Text style={styles.subtitle}>
        Who is ready for an adventure across India today?
      </Text>

      {loading ? (
        <ActivityIndicator size="large" color="#397653" style={styles.loader} />
      ) : (
        <>
          <View style={styles.profileList}>
            {(["A", "B"] as ProfileSlot[]).map((slot) => {
              const profile = profiles.find(
                (item) => item.profile_slot === slot,
              );

              return (
                <Pressable
                  key={slot}
                  style={[
                    styles.profileCard,
                    profile &&
                      selectedProfile?.id === profile.id &&
                      styles.profileSelected,
                  ]}
                  onPress={() => {
                    if (profile) {
                      setSelectedProfile(profile);
                      setShowCreateForm(false);
                    }
                  }}
                >
                  <View style={styles.avatar}>
                    <Text style={styles.avatarEmoji}>
                      {profile?.avatar_appearance === "girl"
                        ? "👧"
                        : profile?.avatar_appearance === "boy"
                          ? "👦"
                          : "🧒"}
                    </Text>
                  </View>

                  <View style={styles.profileInfo}>
                    <Text style={styles.profileSlot}>PROFILE {slot}</Text>

                    <Text style={styles.profileName}>
                      {profile ? profile.nickname : "Empty explorer slot"}
                    </Text>

                    <Text style={styles.profileAge}>
                      {profile
                        ? `Age group: ${profile.age_band}`
                        : "Create a new child profile"}
                    </Text>
                  </View>

                  {profile ? (
                    <Text style={styles.selectIcon}>
                      {selectedProfile?.id === profile.id ? "✓" : "○"}
                    </Text>
                  ) : (
                    <Text style={styles.addIcon}>+</Text>
                  )}
                </Pressable>
              );
            })}
          </View>

          {availableSlot && !showCreateForm && (
            <Pressable
              style={styles.createButton}
              onPress={() => setShowCreateForm(true)}
            >
              <Text style={styles.createButtonText}>
                + Create {availableSlot === "A" ? "First" : "Second"} Profile
              </Text>
            </Pressable>
          )}

          {showCreateForm && (
            <View style={styles.formCard}>
              <Text style={styles.formTitle}>
                Create Profile {availableSlot}
              </Text>

              <Text style={styles.label}>Explorer nickname</Text>

              <TextInput
                style={styles.input}
                placeholder="Enter a nickname"
                placeholderTextColor="#999"
                value={nickname}
                onChangeText={setNickname}
                maxLength={40}
              />

              <Text style={styles.label}>Choose age group</Text>

              <View style={styles.choiceRow}>
                {renderChoice("4–6", "4-6", ageBand, setAgeBand)}
                {renderChoice("7–8", "7-8", ageBand, setAgeBand)}
                {renderChoice("9–10", "9-10", ageBand, setAgeBand)}
              </View>

              <Text style={styles.label}>Avatar appearance</Text>

              <View style={styles.choiceRow}>
                {renderChoice(
                  "🧒 Explorer",
                  "explorer",
                  appearance,
                  setAppearance,
                )}
                {renderChoice("👦 Boy", "boy", appearance, setAppearance)}
                {renderChoice("👧 Girl", "girl", appearance, setAppearance)}
              </View>

              <Text style={styles.label}>Outfit</Text>

              <View style={styles.choiceRow}>
                {renderChoice("Default", "default", outfit, setOutfit)}
                {renderChoice("Traditional", "traditional", outfit, setOutfit)}
                {renderChoice("Explorer", "explorer", outfit, setOutfit)}
              </View>

              <Pressable
                style={[styles.saveButton, saving && styles.disabledButton]}
                onPress={createProfile}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator color="#FFFFFF" />
                ) : (
                  <Text style={styles.saveButtonText}>Create Profile</Text>
                )}
              </Pressable>

              <Pressable
                style={styles.cancelButton}
                onPress={() => setShowCreateForm(false)}
              >
                <Text style={styles.cancelText}>Cancel</Text>
              </Pressable>
            </View>
          )}

          {selectedProfile && (
            <Pressable
              style={styles.continueButton}
              onPress={continueAdventure}
            >
              <Text style={styles.continueButtonText}>
                Continue Adventure →
              </Text>
            </Pressable>
          )}
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#FFF8EC",
  },
  content: {
    padding: 24,
    paddingTop: 55,
    paddingBottom: 45,
  },
  train: {
    fontSize: 48,
    textAlign: "center",
    marginBottom: 12,
  },
  title: {
    fontSize: 27,
    fontWeight: "900",
    color: "#285C42",
    textAlign: "center",
  },
  subtitle: {
    color: "#806C58",
    textAlign: "center",
    fontSize: 14,
    marginTop: 9,
    marginBottom: 30,
  },
  loader: {
    marginTop: 50,
  },
  profileList: {
    gap: 15,
  },
  profileCard: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#FFFFFF",
    borderWidth: 2,
    borderColor: "#E9DFC9",
    borderRadius: 20,
    padding: 16,
  },
  profileSelected: {
    borderColor: "#397653",
    backgroundColor: "#EDF6E9",
  },
  avatar: {
    width: 58,
    height: 58,
    borderRadius: 29,
    backgroundColor: "#FFF0D9",
    alignItems: "center",
    justifyContent: "center",
  },
  avatarEmoji: {
    fontSize: 34,
  },
  profileInfo: {
    flex: 1,
    marginLeft: 14,
  },
  profileSlot: {
    color: "#B4773D",
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1,
  },
  profileName: {
    color: "#344B3C",
    fontSize: 17,
    fontWeight: "800",
    marginTop: 4,
  },
  profileAge: {
    color: "#8B8173",
    fontSize: 12,
    marginTop: 4,
  },
  selectIcon: {
    color: "#397653",
    fontSize: 25,
    fontWeight: "900",
  },
  addIcon: {
    color: "#397653",
    fontSize: 27,
    fontWeight: "700",
  },
  createButton: {
    backgroundColor: "#FCE8C8",
    padding: 16,
    borderRadius: 15,
    alignItems: "center",
    marginTop: 20,
  },
  createButtonText: {
    color: "#92552F",
    fontWeight: "800",
    fontSize: 14,
  },
  formCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 20,
    padding: 20,
    marginTop: 22,
  },
  formTitle: {
    color: "#285C42",
    fontSize: 21,
    fontWeight: "900",
    marginBottom: 12,
  },
  label: {
    color: "#444",
    fontSize: 13,
    fontWeight: "700",
    marginTop: 17,
    marginBottom: 9,
  },
  input: {
    backgroundColor: "#FFF9F0",
    borderWidth: 1,
    borderColor: "#E9DFC9",
    borderRadius: 12,
    padding: 14,
    color: "#333",
    fontSize: 15,
  },
  choiceRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  choice: {
    backgroundColor: "#FFF8EC",
    borderWidth: 1,
    borderColor: "#E9DFC9",
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 11,
  },
  choiceSelected: {
    backgroundColor: "#EAF4E8",
    borderColor: "#397653",
  },
  choiceText: {
    color: "#766B5D",
    fontSize: 12,
    fontWeight: "600",
  },
  choiceTextSelected: {
    color: "#285C42",
    fontWeight: "800",
  },
  saveButton: {
    backgroundColor: "#397653",
    padding: 16,
    borderRadius: 13,
    alignItems: "center",
    marginTop: 25,
  },
  disabledButton: {
    opacity: 0.6,
  },
  saveButtonText: {
    color: "#FFFFFF",
    fontWeight: "800",
    fontSize: 15,
  },
  cancelButton: {
    alignItems: "center",
    padding: 13,
  },
  cancelText: {
    color: "#9A705A",
    fontWeight: "700",
  },
  continueButton: {
    backgroundColor: "#E66C4D",
    padding: 17,
    borderRadius: 16,
    alignItems: "center",
    marginTop: 25,
  },
  continueButtonText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "800",
  },
});
