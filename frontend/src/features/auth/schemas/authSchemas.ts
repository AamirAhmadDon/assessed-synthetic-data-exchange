import { z } from 'zod'

export const loginSchema = z.object({
  username: z
    .string()
    .trim()
    .min(1, { error: 'Enter your username or email.' }),
  password: z.string().min(1, { error: 'Enter your password.' }),
})

export type LoginFormValues = z.infer<typeof loginSchema>

const USERNAME_PATTERN = /^[\p{L}\p{N}_.@+-]+$/u

export const registerSchema = z
  .object({
    first_name: z
      .string()
      .trim()
      .max(150, { error: 'First name must be 150 characters or fewer.' }),
    last_name: z
      .string()
      .trim()
      .max(150, { error: 'Last name must be 150 characters or fewer.' }),
    username: z
      .string()
      .trim()
      .min(1, { error: 'Enter a username.' })
      .max(150, { error: 'Username must be 150 characters or fewer.' })
      .regex(USERNAME_PATTERN, {
        error: 'Username may contain only letters, digits and @/./+/-/_ characters.',
      }),
    email: z
      .string()
      .trim()
      .min(1, { error: 'Enter your email address.' })
      .max(254, { error: 'Email must be 254 characters or fewer.' })
      .pipe(z.email({ error: 'Enter a valid email address.' })),
    password: z
      .string()
      .min(1, { error: 'Enter a password.' })
      .min(8, { error: 'Password must be at least 8 characters.' })
      .max(128, { error: 'Password must be 128 characters or fewer.' }),
    password_confirm: z
      .string()
      .min(1, { error: 'Confirm your password.' }),
  })
  .superRefine((values, ctx) => {
    if (
      values.password_confirm.length > 0 &&
      values.password !== values.password_confirm
    ) {
      ctx.addIssue({
        code: 'custom',
        path: ['password_confirm'],
        message: 'Passwords do not match.',
      })
    }
  })

export type RegisterFormValues = z.infer<typeof registerSchema>
