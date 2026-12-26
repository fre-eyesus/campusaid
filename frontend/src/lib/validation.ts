/** Client-side validation that mirrors the backend rules (the backend remains authoritative). */
import { z } from "zod";

export const PASSWORD_MIN = 10;

export const email = z
  .string()
  .trim()
  .min(1, "Enter your email address.")
  .max(254)
  .email("Enter a valid email address.");

export const strongPassword = z
  .string()
  .min(PASSWORD_MIN, `Use at least ${PASSWORD_MIN} characters.`)
  .max(128, "Use at most 128 characters.")
  .refine(
    (value) =>
      [/[a-z]/, /[A-Z]/, /[0-9]/, /[^A-Za-z0-9]/].filter((pattern) => pattern.test(value)).length >=
      3,
    "Include at least three of: lowercase, uppercase, numbers, symbols.",
  );

export const fullName = z
  .string()
  .trim()
  .min(2, "Enter your full name.")
  .max(120, "Use at most 120 characters.");

export const studentId = z
  .string()
  .trim()
  .toUpperCase()
  .regex(/^[A-Z0-9][A-Z0-9/-]{2,31}$/, "Use 3-32 characters: letters, numbers, '/' or '-'.");

export const loginSchema = z.object({
  email,
  password: z.string().min(1, "Enter your password."),
});

export const registerSchema = z
  .object({
    full_name: fullName,
    student_id: studentId,
    email,
    password: strongPassword,
    password_confirm: z.string().min(1, "Confirm your password."),
  })
  .refine((data) => data.password === data.password_confirm, {
    path: ["password_confirm"],
    message: "Passwords don't match.",
  });

export const forgotPasswordSchema = z.object({ email });

export const resetPasswordSchema = z
  .object({
    new_password: strongPassword,
    new_password_confirm: z.string().min(1, "Confirm your password."),
  })
  .refine((data) => data.new_password === data.new_password_confirm, {
    path: ["new_password_confirm"],
    message: "Passwords don't match.",
  });

export const profileSchema = z.object({
  full_name: fullName,
  department_id: z.string().optional(),
});

export const changePasswordSchema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: strongPassword,
    new_password_confirm: z.string().min(1, "Confirm your new password."),
  })
  .refine((data) => data.new_password === data.new_password_confirm, {
    path: ["new_password_confirm"],
    message: "Passwords don't match.",
  });

export type LoginValues = z.infer<typeof loginSchema>;
export type RegisterValues = z.infer<typeof registerSchema>;
export type ForgotPasswordValues = z.infer<typeof forgotPasswordSchema>;
export type ResetPasswordValues = z.infer<typeof resetPasswordSchema>;
export type ProfileValues = z.infer<typeof profileSchema>;
export type ChangePasswordValues = z.infer<typeof changePasswordSchema>;

// ---- Requests ----

const longText = (empty: string) =>
  z.string().trim().min(1, empty).max(5000, "Use at most 5,000 characters.");

export const inquirySchema = z.object({
  title: z.string().trim().min(3, "Use at least 3 characters.").max(160, "Use at most 160."),
  category: z.string().min(1, "Choose a category."),
  description: longText("Describe your question."),
});

export const transcriptSchema = z.object({
  request_type_id: z.string().min(1, "Choose a request type."),
  department_id: z.string().min(1, "Choose your department."),
  program: z.string().trim().min(3, "Enter your programme.").max(120, "Use at most 120."),
  year_of_study: z.string().min(1, "Choose your year."),
  purpose: longText("Say what the transcript is for."),
  additional_information: z.string().trim().max(5000, "Use at most 5,000 characters."),
});

export type InquiryValues = z.infer<typeof inquirySchema>;
export type TranscriptValues = z.infer<typeof transcriptSchema>;

// ---- Administration ----

export const staffSchema = z.object({
  full_name: fullName,
  email,
  role: z.enum(["staff", "admin"]),
  department_id: z.string(),
  password: strongPassword,
  can_manage_documents: z.boolean(),
});
export type StaffValues = z.infer<typeof staffSchema>;

export const namedItemSchema = z.object({
  name: z.string().trim().min(3, "Use at least 3 characters.").max(120, "Use at most 120."),
  description: z.string().trim().max(1000, "Use at most 1,000 characters."),
});
export type NamedItemValues = z.infer<typeof namedItemSchema>;

export const documentSchema = z.object({
  title: z.string().trim().min(3, "Use at least 3 characters.").max(200, "Use at most 200."),
  category: z.string().min(1, "Choose a category."),
  academic_period: z.string().trim().max(60, "Use at most 60 characters."),
  description: z.string().trim().max(2000, "Use at most 2,000 characters."),
});
export type DocumentValues = z.infer<typeof documentSchema>;
