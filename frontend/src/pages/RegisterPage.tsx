import { useState, type FormEvent } from 'react'
import { Link, Navigate } from 'react-router'
import { errorMessage } from '../api/client'
import { AuthCard } from '../components/auth/AuthCard'
import { Button } from '../components/ui/Button'
import { FormError } from '../components/ui/FormError'
import { TextInput } from '../components/ui/TextInput'
import { SessionStartError } from '../context/AuthContext'
import { useAuth } from '../hooks/useAuth'
import { useAuthOptions } from '../hooks/useAuthOptions'

const MIN_PASSWORD_LENGTH = 8

export function RegisterPage() {
  const { user, register } = useAuth()
  const { registration } = useAuthOptions()
  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [passwordRepeat, setPasswordRepeat] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [accountCreated, setAccountCreated] = useState(false)

  if (user !== null) {
    return <Navigate to="/" replace />
  }

  if (accountCreated) {
    return (
      <AuthCard
        title="Konto zostało założone"
        description="Nie udało się od razu zalogować. Zaloguj się swoim e-mailem i hasłem."
        footer={<Link to="/login">Przejdź do logowania</Link>}
      />
    )
  }

  if (registration === 'disabled') {
    return (
      <AuthCard
        title="Rejestracja jest wyłączona"
        description="Konto może założyć administrator."
        footer={<Link to="/login">Wróć do logowania</Link>}
      />
    )
  }

  // Do odpowiedzi backendu sam nagłówek: formularz nie mruga przy wyłączonej rejestracji.
  if (registration === 'loading') {
    return <AuthCard title="Załóż konto w MitreAI" />
  }

  function validate(): string | null {
    if (!displayName.trim()) {
      return 'Podaj nazwę wyświetlaną'
    }
    // Znaki liczone jak w backendzie: emoji to jeden znak, a password.length liczy je podwójnie.
    if (Array.from(password).length < MIN_PASSWORD_LENGTH) {
      return `Hasło musi mieć co najmniej ${MIN_PASSWORD_LENGTH} znaków`
    }
    if (password !== passwordRepeat) {
      return 'Hasła nie są takie same'
    }
    return null
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const validationError = validate()
    setError(validationError)
    if (validationError) {
      return
    }

    setIsSubmitting(true)
    try {
      await register(email, password, displayName.trim())
    } catch (caught) {
      if (caught instanceof SessionStartError) {
        setAccountCreated(true)
      } else {
        setError(errorMessage(caught))
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthCard
      title="Załóż konto w MitreAI"
      onSubmit={handleSubmit}
      footer={
        <>
          Masz już konto? <Link to="/login">Zaloguj się</Link>
        </>
      }
    >
      <TextInput
        label="Nazwa wyświetlana"
        name="displayName"
        autoComplete="nickname"
        maxLength={100}
        value={displayName}
        onChange={(event) => setDisplayName(event.target.value)}
        required
      />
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
        label={`Hasło (co najmniej ${MIN_PASSWORD_LENGTH} znaków)`}
        type="password"
        name="password"
        autoComplete="new-password"
        minLength={MIN_PASSWORD_LENGTH}
        maxLength={128}
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        required
      />
      <TextInput
        label="Powtórz hasło"
        type="password"
        name="passwordRepeat"
        autoComplete="new-password"
        maxLength={128}
        value={passwordRepeat}
        onChange={(event) => setPasswordRepeat(event.target.value)}
        required
      />
      <FormError message={error} />
      <Button type="submit" fullWidth disabled={isSubmitting}>
        {isSubmitting ? 'Zakładanie konta…' : 'Załóż konto'}
      </Button>
    </AuthCard>
  )
}
