import { useState, type FormEvent } from 'react'
import { Link, Navigate } from 'react-router'
import { errorMessage } from '../api/client'
import { AuthCard } from '../components/auth/AuthCard'
import { Button } from '../components/ui/Button'
import { FormError } from '../components/ui/FormError'
import { TextInput } from '../components/ui/TextInput'
import { useAuth } from '../hooks/useAuth'
import { useAuthOptions } from '../hooks/useAuthOptions'

export function LoginPage() {
  const { user, login } = useAuth()
  const { registration } = useAuthOptions()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (user !== null) {
    return <Navigate to="/" replace />
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      await login(email, password)
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      setIsSubmitting(false)
    }
  }

  // Do odpowiedzi backendu stopka jest pusta: link nie mruga przy wyłączonej rejestracji.
  const footer =
    registration === 'loading' ? null : registration === 'disabled' ? (
      'Konto zakłada administrator.'
    ) : (
      <>
        Nie masz konta? <Link to="/register">Zarejestruj się</Link>
      </>
    )

  return (
    <AuthCard title="Zaloguj się do MitreAI" onSubmit={handleSubmit} footer={footer}>
      <TextInput
        label="E-mail"
        type="email"
        name="email"
        autoComplete="email"
        value={email}
        onChange={(event) => setEmail(event.target.value)}
        required
      />
      <TextInput
        label="Hasło"
        type="password"
        name="password"
        autoComplete="current-password"
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        required
      />
      <FormError message={error} />
      <Button type="submit" fullWidth disabled={isSubmitting}>
        {isSubmitting ? 'Logowanie…' : 'Zaloguj się'}
      </Button>
    </AuthCard>
  )
}
