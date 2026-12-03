// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'

import { $petGallery, PET_SCALE_DEFAULT } from '@/store/pet-gallery'

import { PetSettings } from './pet-settings'

afterEach(() => {
  cleanup()
  $petGallery.set(null)
})

it('lets the size slider return to the default pet scale', () => {
  $petGallery.set({ active: '', enabled: true, pets: [] })
  render(<PetSettings />)

  const slider = screen.getByRole<HTMLInputElement>('slider')
  slider.valueAsNumber = PET_SCALE_DEFAULT
  expect(slider.validity.stepMismatch).toBe(false)
  expect(slider.valueAsNumber).toBe(PET_SCALE_DEFAULT)
})
