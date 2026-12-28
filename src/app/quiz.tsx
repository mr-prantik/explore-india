import { router, useLocalSearchParams } from "expo-router";
import * as SecureStore from "expo-secure-store";
import { useEffect, useState } from "react";
import {
    ActivityIndicator,
    Pressable,
    SafeAreaView,
    ScrollView,
    StyleSheet,
    Text,
    View,
} from "react-native";
import { apiRequest } from "../services/api";

type QuizQuestion = {
  id: string;
  category: string;
  question: string;
  options: string[];
};

type QuizStartResponse = {
  attempt_id: string;
  child_profile_id: string;
  state_name: string;
  age_band: string;
  total_questions: number;
  questions: QuizQuestion[];
};

type QuizResult = {
  state_name: string;
  score: number;
  total_questions: number;
  required_score: number;
  passed: boolean;
  stamp_awarded: boolean;
  message: string;
};

export default function QuizScreen() {
  const params = useLocalSearchParams<{ state: string }>();
  const stateName = Array.isArray(params.state)
    ? params.state[0]
    : params.state;

  const [quiz, setQuiz] = useState<QuizStartResponse | null>(null);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<QuizResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function startQuiz() {
      try {
        if (!stateName) {
          throw new Error("No destination was selected.");
        }

        const profileId = await SecureStore.getItemAsync(
          "explore_india_selected_profile",
        );

        if (!profileId) {
          throw new Error("Please select an explorer profile first.");
        }

        const response = await apiRequest<QuizStartResponse>(
          "/api/quiz/start",
          {
            method: "POST",
            body: JSON.stringify({
              child_profile_id: profileId,
              state_name: stateName,
            }),
          },
        );

        if (active) {
          setQuiz(response);
        }
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Could not start the quiz.",
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    startQuiz();

    return () => {
      active = false;
    };
  }, [stateName]);

  function selectAnswer(answer: string) {
    if (!quiz || submitting) return;

    const question = quiz.questions[currentIndex];

    setAnswers((previous) => ({
      ...previous,
      [question.id]: answer,
    }));
  }

  async function handleNext() {
    if (!quiz) return;

    const question = quiz.questions[currentIndex];

    if (!answers[question.id]) {
      setError("Choose an answer before continuing!");
      return;
    }

    setError("");

    if (currentIndex < quiz.questions.length - 1) {
      setCurrentIndex((previous) => previous + 1);
      return;
    }

    try {
      setSubmitting(true);

      const response = await apiRequest<QuizResult>("/api/quiz/submit", {
        method: "POST",
        body: JSON.stringify({
          attempt_id: quiz.attempt_id,
          answers,
        }),
      });

      setResult(response);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not submit your answers.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  function goBack() {
    router.replace({
      pathname: "/discover",
      params: { state: stateName || "" },
    });
  }

  if (loading) {
    return (
      <SafeAreaView style={styles.center}>
        <ActivityIndicator size="large" color="#E58B35" />
        <Text style={styles.loadingText}>Preparing your adventure quiz...</Text>
      </SafeAreaView>
    );
  }

  if (error && !quiz) {
    return (
      <SafeAreaView style={styles.center}>
        <Text style={styles.emoji}>🚂</Text>
        <Text style={styles.heading}>Oops!</Text>
        <Text style={styles.body}>{error}</Text>
        <Pressable style={styles.primaryButton} onPress={goBack}>
          <Text style={styles.primaryButtonText}>Back to Discover</Text>
        </Pressable>
      </SafeAreaView>
    );
  }

  if (result && quiz) {
    return (
      <SafeAreaView style={styles.container}>
        <View style={styles.resultContainer}>
          <Text style={styles.emoji}>{result.passed ? "🏆" : "🌟"}</Text>

          <Text style={styles.heading}>
            {result.passed ? "Wonderful work!" : "Good try, Explorer!"}
          </Text>

          <Text style={styles.body}>{result.message}</Text>

          <View style={styles.scoreCard}>
            <Text style={styles.scoreLabel}>YOUR SCORE</Text>
            <Text style={styles.score}>
              {result.score}/{result.total_questions}
            </Text>
            <Text style={styles.scoreLabel}>
              Required: {result.required_score} correct answers
            </Text>
          </View>

          {result.stamp_awarded ? (
            <View style={styles.rewardCard}>
              <Text style={styles.rewardEmoji}>🎖️</Text>
              <Text style={styles.rewardTitle}>Passport stamp earned!</Text>
              <Text style={styles.body}>{result.state_name}</Text>
            </View>
          ) : (
            <Text style={styles.body}>
              Keep exploring and try the challenge again!
            </Text>
          )}

          <Pressable style={styles.primaryButton} onPress={goBack}>
            <Text style={styles.primaryButtonText}>Back to Discover</Text>
          </Pressable>
        </View>
      </SafeAreaView>
    );
  }

  if (!quiz || quiz.questions.length === 0) {
    return (
      <SafeAreaView style={styles.center}>
        <Text style={styles.heading}>Quiz unavailable</Text>
        <Text style={styles.body}>
          There are no questions available for this destination yet.
        </Text>
        <Pressable style={styles.primaryButton} onPress={goBack}>
          <Text style={styles.primaryButtonText}>Back to Discover</Text>
        </Pressable>
      </SafeAreaView>
    );
  }

  const question = quiz.questions[currentIndex];
  const selectedAnswer = answers[question.id];
  const progress = ((currentIndex + 1) / quiz.total_questions) * 100;

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView contentContainerStyle={styles.scrollContent}>
        <Pressable onPress={goBack}>
          <Text style={styles.backButton}>← Back to Discover</Text>
        </Pressable>

        <Text style={styles.eyebrow}>YOUR INDIA ADVENTURE</Text>
        <Text style={styles.heading}>Quiz Time! 🎯</Text>
        <Text style={styles.destination}>{quiz.state_name}</Text>

        <View style={styles.progressHeader}>
          <Text style={styles.progressText}>
            Question {currentIndex + 1} of {quiz.total_questions}
          </Text>
          <Text style={styles.progressText}>{quiz.age_band} years</Text>
        </View>

        <View style={styles.progressTrack}>
          <View style={[styles.progressFill, { width: `${progress}%` }]} />
        </View>

        <View style={styles.questionCard}>
          <Text style={styles.category}>{question.category}</Text>
          <Text style={styles.question}>{question.question}</Text>

          {question.options.map((option, index) => {
            const selected = selectedAnswer === option;

            return (
              <Pressable
                key={`${question.id}-${index}`}
                style={[styles.option, selected && styles.selectedOption]}
                onPress={() => selectAnswer(option)}
              >
                <Text
                  style={[
                    styles.optionText,
                    selected && styles.selectedOptionText,
                  ]}
                >
                  {String.fromCharCode(65 + index)}. {option}
                </Text>

                {selected && <Text style={styles.checkmark}>✓</Text>}
              </Pressable>
            );
          })}
        </View>

        {error ? <Text style={styles.errorText}>{error}</Text> : null}

        <Pressable
          style={[
            styles.primaryButton,
            (!selectedAnswer || submitting) && styles.disabledButton,
          ]}
          disabled={!selectedAnswer || submitting}
          onPress={handleNext}
        >
          {submitting ? (
            <ActivityIndicator color="#FFFFFF" />
          ) : (
            <Text style={styles.primaryButtonText}>
              {currentIndex === quiz.questions.length - 1
                ? "Finish Quiz"
                : "Next Question →"}
            </Text>
          )}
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
  center: {
    flex: 1,
    backgroundColor: "#FFF8EC",
    justifyContent: "center",
    alignItems: "center",
    padding: 28,
  },
  scrollContent: {
    padding: 22,
    paddingBottom: 40,
  },
  backButton: {
    color: "#8C6748",
    fontSize: 15,
    fontWeight: "600",
    marginBottom: 28,
  },
  eyebrow: {
    color: "#D58A43",
    fontSize: 12,
    fontWeight: "800",
    letterSpacing: 2,
  },
  heading: {
    fontSize: 30,
    fontWeight: "800",
    color: "#493323",
    marginTop: 8,
  },
  destination: {
    color: "#A4774F",
    fontSize: 17,
    marginTop: 5,
    marginBottom: 28,
  },
  progressHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 10,
  },
  progressText: {
    color: "#80664F",
    fontWeight: "600",
    fontSize: 13,
  },
  progressTrack: {
    height: 9,
    backgroundColor: "#EADBC7",
    borderRadius: 10,
    overflow: "hidden",
    marginBottom: 24,
  },
  progressFill: {
    height: "100%",
    backgroundColor: "#E89A48",
    borderRadius: 10,
  },
  questionCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 22,
    padding: 20,
    borderWidth: 1,
    borderColor: "#F0E3D2",
  },
  category: {
    color: "#D58A43",
    fontSize: 12,
    fontWeight: "800",
    textTransform: "uppercase",
    marginBottom: 15,
  },
  question: {
    color: "#493323",
    fontSize: 21,
    fontWeight: "700",
    lineHeight: 30,
    marginBottom: 24,
  },
  option: {
    minHeight: 58,
    borderRadius: 14,
    borderWidth: 1.5,
    borderColor: "#E9DDCE",
    paddingHorizontal: 15,
    paddingVertical: 13,
    marginBottom: 12,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  selectedOption: {
    borderColor: "#D98B3F",
    backgroundColor: "#FFF0D9",
  },
  optionText: {
    color: "#604B39",
    fontSize: 15,
    fontWeight: "600",
    flex: 1,
  },
  selectedOptionText: {
    color: "#A45D20",
  },
  checkmark: {
    color: "#C8792F",
    fontSize: 20,
    fontWeight: "800",
    marginLeft: 8,
  },
  primaryButton: {
    backgroundColor: "#E58B35",
    paddingVertical: 17,
    borderRadius: 16,
    alignItems: "center",
    marginTop: 24,
  },
  primaryButtonText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "800",
  },
  disabledButton: {
    opacity: 0.45,
  },
  errorText: {
    color: "#C0392B",
    marginTop: 14,
    fontWeight: "600",
  },
  loadingText: {
    color: "#80664F",
    marginTop: 18,
    fontSize: 15,
  },
  emoji: {
    fontSize: 65,
    marginBottom: 12,
  },
  body: {
    color: "#80664F",
    fontSize: 16,
    textAlign: "center",
    lineHeight: 24,
    marginTop: 12,
  },
  resultContainer: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
  },
  scoreCard: {
    width: "100%",
    backgroundColor: "#FFFFFF",
    borderRadius: 20,
    padding: 22,
    alignItems: "center",
    marginTop: 28,
    borderWidth: 1,
    borderColor: "#F0E3D2",
  },
  scoreLabel: {
    color: "#987B60",
    fontSize: 12,
    fontWeight: "800",
    letterSpacing: 1,
  },
  score: {
    color: "#D98232",
    fontSize: 48,
    fontWeight: "900",
    marginVertical: 8,
  },
  rewardCard: {
    backgroundColor: "#FFF0D9",
    borderRadius: 18,
    padding: 18,
    width: "100%",
    alignItems: "center",
    marginTop: 20,
  },
  rewardEmoji: {
    fontSize: 40,
  },
  rewardTitle: {
    color: "#A45D20",
    fontWeight: "800",
    fontSize: 18,
    marginTop: 8,
  },
});
