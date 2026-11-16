import { configure } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'

// A busy shared server makes the default 1 s waits flaky.
configure({ asyncUtilTimeout: 5000 })
