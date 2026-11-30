export type DoubtStatus =
  | "Draft"
  | "Submitted"
  | "Pending Teacher"
  | "Answered"
  | "Follow-up"
  | "Resolved";

export type DoubtPriority = "Normal" | "Urgent";

export interface DemoClassroom {
  id: string;
  name: string;
  code: string;
  teacherName: string;
  subjects: string[];
  studentCount: number;
}

export interface DemoDoubtItem {
  id: string;
  classroomId: string;
  subject: string;
  topic: string | null;
  originalTranscript: string;
  languageLabel: string;
  translation: string | null;
  structuredQuestion: string;
  anonymous: boolean;
  studentDisplayName: string;
  priority: DoubtPriority;
  status: DoubtStatus;
  createdAtLabel: string;
  teacherResponsePreview?: string;
  aiDraftSuggestion?: string;
  replies?: Array<{
    id: string;
    doubt_id: string;
    author_id: string | null;
    author_role: "student" | "teacher";
    author_name: string;
    message: string;
    created_at: string;
  }>;
}

export const DEMO_CLASSROOMS: DemoClassroom[] = [
  {
    id: "cls-cs201",
    name: "CS201 — Data Structures & Algorithms",
    code: "DSA-2026",
    teacherName: "Prof. Ananya Rao",
    subjects: ["Recursion", "Trees & Graphs", "Dynamic Programming"],
    studentCount: 42,
  },
  {
    id: "cls-ma102",
    name: "MA102 — Linear Algebra & Calculus",
    code: "CALC-102",
    teacherName: "Dr. Karthik Reddy",
    subjects: ["Eigenvalues", "Integration", "Vector Spaces"],
    studentCount: 38,
  },
];

export const DEMO_STUDENT_DOUBTS: DemoDoubtItem[] = [
  {
    id: "dbt-101",
    classroomId: "cls-cs201",
    subject: "Recursion",
    topic: "Base Case & Call Stack",
    originalTranscript:
      "Sir, recursion lo base case miss aithe stack overflow enduku osthundi? Loop laga infinite run avvada?",
    languageLabel: "Telugu-English (Demo Sample)",
    translation:
      "Sir, if the base case is missing in recursion, why does a stack overflow happen? Doesn't it just run infinitely like a loop?",
    structuredQuestion:
      "In recursion, why does omitting a base case cause a stack overflow error instead of simply running indefinitely like a standard while-loop?",
    anonymous: true,
    studentDisplayName: "Anonymous Student",
    priority: "Urgent",
    status: "Pending Teacher",
    createdAtLabel: "12 mins ago",
    aiDraftSuggestion:
      "Great question. Each recursive call pushes a new stack frame (return address + local variables) onto finite call-stack memory, whereas a while-loop reuses the same frame.",
  },
  {
    id: "dbt-102",
    classroomId: "cls-cs201",
    subject: "Trees & Graphs",
    topic: "BFS vs DFS",
    originalTranscript:
      "When should we prefer DFS over BFS if both visit every node in an unweighted graph?",
    languageLabel: "English (Demo Sample)",
    translation: null,
    structuredQuestion:
      "For an unweighted graph where all nodes must be visited, when is DFS preferred over BFS in terms of memory or path properties?",
    anonymous: false,
    studentDisplayName: "Rohan Sharma",
    priority: "Normal",
    status: "Answered",
    createdAtLabel: "Yesterday",
    teacherResponsePreview:
      "Use BFS when you need the shortest path in unweighted graphs. Use DFS when checking cycle/connectivity or when tree depth is smaller than branching factor (lower memory).",
    aiDraftSuggestion:
      "BFS guarantees shortest path in unweighted graphs; DFS uses less memory on wide graphs and fits cycle detection or topological sorting.",
  },
  {
    id: "dbt-103",
    classroomId: "cls-ma102",
    subject: "Eigenvalues",
    topic: null,
    originalTranscript:
      "Can an eigenvalue be zero even if the matrix has non-zero entries everywhere?",
    languageLabel: "English (Demo Sample)",
    translation: null,
    structuredQuestion:
      "Can a matrix with all non-zero entries still have zero as an eigenvalue, and what does that say about its invertibility?",
    anonymous: true,
    studentDisplayName: "Anonymous Student",
    priority: "Normal",
    status: "Resolved",
    createdAtLabel: "2 days ago",
    teacherResponsePreview:
      "Yes! Take a 2x2 matrix of all 1s. Its rows are linearly dependent, so determinant is 0 and 0 is an eigenvalue—meaning it is not invertible.",
  },
];
