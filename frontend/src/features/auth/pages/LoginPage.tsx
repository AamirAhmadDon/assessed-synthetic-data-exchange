import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowRight, Info } from 'lucide-react'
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
import { loginSchema, type LoginFormValues } from '../schemas/authSchemas'

const LOGIN_FIELDS = ['username', 'password'] as const

export function LoginPage() {
  useDocumentTitle('Sign in')
  const { login, notice } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [formError, setFormError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    clearErrors,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { username: '', password: '' },
  })

  const onSubmit = async (values: LoginFormValues) => {
    clearErrors()
    setFormError(null)

    try {
      await login(values)
      navigate(getPostAuthRedirect(location.state), { replace: true })
    } catch (error) {
      const mapped = mapAuthServerError(error, LOGIN_FIELDS)
      for (const field of LOGIN_FIELDS) {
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
          Welcome back
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-asde-ink">
          Sign in to ASDE
        </h1>
        <p className="mt-2 text-sm leading-6 text-asde-muted-strong">
          Use your username or email address to access your workspace.
        </p>
      </div>

      {notice ? (
        <div
          role="status"
          className="mb-4 flex items-start gap-2.5 rounded-md border border-asde-warning/25 bg-asde-warning-soft px-3.5 py-3 text-sm leading-5 text-asde-warning"
        >
          <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
          <p>{notice}</p>
        </div>
      ) : null}

      <form
        noValidate
        onSubmit={handleSubmit(onSubmit)}
        className="space-y-5"
      >
        <FormAlert message={formError} className="mb-4" />

        <FormField
          id="login-username"
          label="Username or email"
          error={errors.username?.message}
        >
          {({ describedBy, invalid }) => (
            <Input
              id="login-username"
              type="text"
              autoComplete="username"
              placeholder="you@example.com or username"
              aria-invalid={invalid || undefined}
              aria-describedby={describedBy}
              disabled={isSubmitting}
              {...register('username')}
            />
          )}
        </FormField>

        <FormField
          id="login-password"
          label="Password"
          error={errors.password?.message}
        >
          {({ describedBy, invalid }) => (
            <PasswordInput
              id="login-password"
              autoComplete="current-password"
              aria-invalid={invalid || undefined}
              aria-describedby={describedBy}
              disabled={isSubmitting}
              {...register('password')}
            />
          )}
        </FormField>

        <Button
          type="submit"
          className="mt-2 w-full"
          isLoading={isSubmitting}
          loadingText="Signing in..."
        >
          Sign in
          <ArrowRight aria-hidden="true" className="h-4 w-4" />
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-asde-muted-strong">
        New to ASDE?{' '}
        <Link
          to="/register"
          state={location.state}
          className="rounded-sm font-semibold text-asde-copper-strong underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-asde-copper"
        >
          Create an account
        </Link>
      </p>
    </AuthLayout>
  )
}
