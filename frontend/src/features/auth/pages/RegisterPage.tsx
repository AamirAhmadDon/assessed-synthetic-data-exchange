import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate } from 'react-router'

import { FormAlert } from '@/components/common/FormAlert'
import { FormField } from '@/components/common/FormField'
import { PasswordInput } from '@/components/common/PasswordInput'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { getPostAuthRedirect } from '@/lib/navigation'

import { AuthLayout } from '../components/AuthLayout'
import { useAuth } from '../hooks/useAuth'
import { mapAuthServerError } from '../lib/mapAuthServerError'
import {
  registerSchema,
  type RegisterFormValues,
} from '../schemas/authSchemas'

const REGISTER_FIELDS = [
  'first_name',
  'last_name',
  'username',
  'email',
  'password',
  'password_confirm',
] as const

export function RegisterPage() {
  useDocumentTitle('Create account')
  const { register: registerAccount } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [formError, setFormError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    clearErrors,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      first_name: '',
      last_name: '',
      username: '',
      email: '',
      password: '',
      password_confirm: '',
    },
  })

  const onSubmit = async (values: RegisterFormValues) => {
    clearErrors()
    setFormError(null)

    try {
      await registerAccount({
        username: values.username,
        email: values.email,
        password: values.password,
        password_confirm: values.password_confirm,
        ...(values.first_name ? { first_name: values.first_name } : {}),
        ...(values.last_name ? { last_name: values.last_name } : {}),
      })
      navigate(getPostAuthRedirect(location.state), { replace: true })
    } catch (error) {
      const mapped = mapAuthServerError(error, REGISTER_FIELDS)
      for (const field of REGISTER_FIELDS) {
        const message = mapped.fieldErrors[field]
        if (message) {
          setError(field, { type: 'server', message })
        }
      }
      setFormError(mapped.formError)
    }
  }

  return (
    <AuthLayout>
      <div className="mb-7">
        <p className="text-xs font-semibold uppercase tracking-[0.18em] text-asde-copper-strong">
          New account
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-asde-ink">
          Create your ASDE account
        </h1>
        <p className="mt-2 text-sm leading-6 text-asde-muted-strong">
          Register as an ASDE member. You can sign in with either your username
          or email afterwards.
        </p>
      </div>

      <form noValidate onSubmit={handleSubmit(onSubmit)} className="space-y-5">
        <FormAlert message={formError} className="mb-4" />

        <FormField
          id="register-username"
          label="Username"
          error={errors.username?.message}
          hint="Letters, digits and @/./+/-/_ only."
        >
          {({ describedBy, invalid }) => (
            <Input
              id="register-username"
              type="text"
              autoComplete="username"
              placeholder="alice"
              aria-invalid={invalid || undefined}
              aria-describedby={describedBy}
              disabled={isSubmitting}
              {...register('username')}
            />
          )}
        </FormField>

        <FormField
          id="register-email"
          label="Email address"
          error={errors.email?.message}
        >
          {({ describedBy, invalid }) => (
            <Input
              id="register-email"
              type="email"
              autoComplete="email"
              placeholder="alice@example.com"
              aria-invalid={invalid || undefined}
              aria-describedby={describedBy}
              disabled={isSubmitting}
              {...register('email')}
            />
          )}
        </FormField>

        <div className="grid gap-5 sm:grid-cols-2 sm:gap-3">
          <FormField
            id="register-first-name"
            label="First name"
            optional
            error={errors.first_name?.message}
          >
            {({ describedBy, invalid }) => (
              <Input
                id="register-first-name"
                type="text"
                autoComplete="given-name"
                placeholder="Alice"
                aria-invalid={invalid || undefined}
                aria-describedby={describedBy}
                disabled={isSubmitting}
                {...register('first_name')}
              />
            )}
          </FormField>

          <FormField
            id="register-last-name"
            label="Last name"
            optional
            error={errors.last_name?.message}
          >
            {({ describedBy, invalid }) => (
              <Input
                id="register-last-name"
                type="text"
                autoComplete="family-name"
                placeholder="Tester"
                aria-invalid={invalid || undefined}
                aria-describedby={describedBy}
                disabled={isSubmitting}
                {...register('last_name')}
              />
            )}
          </FormField>
        </div>

        <FormField
          id="register-password"
          label="Password"
          error={errors.password?.message}
          hint="At least 8 characters. Avoid common or numeric-only passwords."
        >
          {({ describedBy, invalid }) => (
            <PasswordInput
              id="register-password"
              autoComplete="new-password"
              aria-invalid={invalid || undefined}
              aria-describedby={describedBy}
              disabled={isSubmitting}
              {...register('password')}
            />
          )}
        </FormField>

        <FormField
          id="register-password-confirm"
          label="Confirm password"
          error={errors.password_confirm?.message}
        >
          {({ describedBy, invalid }) => (
            <PasswordInput
              id="register-password-confirm"
              autoComplete="new-password"
              aria-invalid={invalid || undefined}
              aria-describedby={describedBy}
              disabled={isSubmitting}
              {...register('password_confirm')}
            />
          )}
        </FormField>

        <Button
          type="submit"
          className="mt-2 w-full"
          isLoading={isSubmitting}
          loadingText="Creating account..."
        >
          Create account
          <ArrowRight aria-hidden="true" className="h-4 w-4" />
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-asde-muted-strong">
        Already have an account?{' '}
        <Link
          to="/login"
          state={location.state}
          className="rounded-sm font-semibold text-asde-copper-strong underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-asde-copper"
        >
          Sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
