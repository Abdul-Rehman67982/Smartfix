import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import {
  registerCustomerApiV1CustomersRegisterPost,
} from "../../../api/generated/customers/customers";
import {
  registerWorkerApiV1WorkersRegisterPost,
} from "../../../api/generated/workers/workers";
import type {
  CustomerRegister,
  UserRole,
  WorkerRegister,
} from "../../../api/generated/models";
import { normalizeApiError } from "../../../api/client/errors";
import { getAuthErrorMessage } from "../auth-errors";

interface RegistrationFormState {
  role: UserRole;
  email: string;
  password: string;
  fullName: string;
  phoneNumber: string;
  address: string;
  city: string;
  bio: string;
  skills: string;
  experienceYears: string;
  serviceAreas: string;
  isAvailable: boolean;
}

const initialForm: RegistrationFormState = {
  role: "customer",
  email: "",
  password: "",
  fullName: "",
  phoneNumber: "",
  address: "",
  city: "",
  bio: "",
  skills: "",
  experienceYears: "0",
  serviceAreas: "",
  isAvailable: true,
};

const inputClass =
  "w-full rounded-xl border border-gray-300 px-3 py-2.5 focus:border-green-700 focus:outline-none focus:ring-2 focus:ring-green-700/20";

function splitCommaSeparated(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export default function RegisterPage() {
  const navigate = useNavigate();
  const submitting = useRef(false);
  const [form, setForm] = useState(initialForm);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) {
      return;
    }

    const skills = splitCommaSeparated(form.skills);
    const serviceAreas = splitCommaSeparated(form.serviceAreas);
    const experienceYears = Number(form.experienceYears);

    if (form.role === "worker" && skills.length > 50) {
      setError("Enter no more than 50 skills.");
      return;
    }
    if (form.role === "worker" && serviceAreas.length > 100) {
      setError("Enter no more than 100 service areas.");
      return;
    }
    if (
      form.role === "worker" &&
      (!Number.isSafeInteger(experienceYears) || experienceYears < 0)
    ) {
      setError("Enter a whole number of experience years, zero or greater.");
      return;
    }

    submitting.current = true;
    setIsSubmitting(true);
    setError(null);

    const common = {
      email: form.email.trim(),
      password: form.password,
      full_name: form.fullName.trim(),
      phone_number: form.phoneNumber.trim(),
    };

    try {
      if (form.role === "customer") {
        const payload: CustomerRegister = {
          ...common,
          address: form.address.trim(),
          city: form.city.trim(),
        };
        await registerCustomerApiV1CustomersRegisterPost(payload);
      } else {
        const payload: WorkerRegister = {
          ...common,
          bio: form.bio.trim() || undefined,
          skills,
          experience_years: experienceYears,
          service_areas: serviceAreas,
          is_available: form.isAvailable,
        };
        await registerWorkerApiV1WorkersRegisterPost(payload);
      }

      navigate("/login", {
        replace: true,
        state: {
          registrationComplete: true,
          verificationEmail: common.email,
        },
      });
    } catch (submitError) {
      if (normalizeApiError(submitError).code === "auth_email_delivery_failed") {
        navigate("/login", {
          replace: true,
          state: {
            registrationComplete: true,
            verificationEmail: common.email,
            verificationDeliveryFailed: true,
          },
        });
        return;
      }
      setError(getAuthErrorMessage(submitError, "registration"));
    } finally {
      submitting.current = false;
      setIsSubmitting(false);
    }
  }

  return (
    <section className="mx-auto max-w-xl">
      <h1 className="text-3xl font-bold tracking-tight">Create an account</h1>
      <p className="mt-2 text-sm text-gray-600">
        Choose the account type that matches how you’ll use SmartFix.
      </p>

      <form
        aria-label="Create account"
        className="mt-8 space-y-5"
        onSubmit={(event) => void handleSubmit(event)}
      >
        <div>
          <label className="mb-2 block text-sm font-medium" htmlFor="register-role">
            Account type
          </label>
          <select
            className={inputClass}
            id="register-role"
            name="role"
            onChange={(event) => {
              const role = event.currentTarget.value;
              if (role === "customer" || role === "worker") {
                setForm((current) => ({ ...current, role }));
              }
              setError(null);
            }}
            value={form.role}
          >
            <option value="customer">Customer</option>
            <option value="worker">Worker</option>
          </select>
        </div>

        <div>
          <label className="mb-2 block text-sm font-medium" htmlFor="register-name">
            Full name
          </label>
          <input
            autoComplete="name"
            className={inputClass}
            id="register-name"
            maxLength={200}
            name="full_name"
            onChange={(event) => {
              const fullName = event.currentTarget.value;
              setForm((current) => ({
                ...current,
                fullName,
              }));
            }}
            required
            value={form.fullName}
          />
        </div>

        <div>
          <label className="mb-2 block text-sm font-medium" htmlFor="register-email">
            Email
          </label>
          <input
            autoComplete="email"
            className={inputClass}
            id="register-email"
            maxLength={320}
            name="email"
            onChange={(event) => {
              const email = event.currentTarget.value;
              setForm((current) => ({
                ...current,
                email,
              }));
            }}
            required
            type="email"
            value={form.email}
          />
        </div>

        <div>
          <label
            className="mb-2 block text-sm font-medium"
            htmlFor="register-password"
          >
            Password
          </label>
          <input
            autoComplete="new-password"
            className={inputClass}
            id="register-password"
            maxLength={128}
            minLength={8}
            name="password"
            onChange={(event) => {
              const password = event.currentTarget.value;
              setForm((current) => ({
                ...current,
                password,
              }));
            }}
            required
            type="password"
            value={form.password}
          />
          <p className="mt-1 text-xs text-gray-500">Use at least 8 characters.</p>
        </div>

        <div>
          <label
            className="mb-2 block text-sm font-medium"
            htmlFor="register-phone"
          >
            Phone number
          </label>
          <input
            autoComplete="tel"
            className={inputClass}
            id="register-phone"
            maxLength={32}
            name="phone_number"
            onChange={(event) => {
              const phoneNumber = event.currentTarget.value;
              setForm((current) => ({
                ...current,
                phoneNumber,
              }));
            }}
            required
            value={form.phoneNumber}
          />
        </div>

        {form.role === "customer" ? (
          <>
            <div>
              <label
                className="mb-2 block text-sm font-medium"
                htmlFor="register-address"
              >
                Address
              </label>
              <textarea
                className={inputClass}
                id="register-address"
                name="address"
                onChange={(event) => {
                  const address = event.currentTarget.value;
                  setForm((current) => ({
                    ...current,
                    address,
                  }));
                }}
                required
                rows={3}
                value={form.address}
              />
            </div>
            <div>
              <label
                className="mb-2 block text-sm font-medium"
                htmlFor="register-city"
              >
                City
              </label>
              <input
                className={inputClass}
                id="register-city"
                maxLength={120}
                name="city"
                onChange={(event) => {
                  const city = event.currentTarget.value;
                  setForm((current) => ({
                    ...current,
                    city,
                  }));
                }}
                required
                value={form.city}
              />
            </div>
          </>
        ) : (
          <>
            <div>
              <label className="mb-2 block text-sm font-medium" htmlFor="register-bio">
                Professional bio (optional)
              </label>
              <textarea
                className={inputClass}
                id="register-bio"
                name="bio"
                onChange={(event) => {
                  const bio = event.currentTarget.value;
                  setForm((current) => ({
                    ...current,
                    bio,
                  }));
                }}
                rows={3}
                value={form.bio}
              />
            </div>
            <div>
              <label
                className="mb-2 block text-sm font-medium"
                htmlFor="register-skills"
              >
                Skills (comma-separated, optional)
              </label>
              <input
                className={inputClass}
                id="register-skills"
                name="skills"
                onChange={(event) => {
                  const skills = event.currentTarget.value;
                  setForm((current) => ({
                    ...current,
                    skills,
                  }));
                }}
                value={form.skills}
              />
            </div>
            <div>
              <label
                className="mb-2 block text-sm font-medium"
                htmlFor="register-experience"
              >
                Experience (years)
              </label>
              <input
                className={inputClass}
                id="register-experience"
                min={0}
                name="experience_years"
                onChange={(event) => {
                  const experienceYears = event.currentTarget.value;
                  setForm((current) => ({
                    ...current,
                    experienceYears,
                  }));
                }}
                required
                step={1}
                type="number"
                value={form.experienceYears}
              />
            </div>
            <div>
              <label
                className="mb-2 block text-sm font-medium"
                htmlFor="register-service-areas"
              >
                Service areas (comma-separated, optional)
              </label>
              <input
                className={inputClass}
                id="register-service-areas"
                name="service_areas"
                onChange={(event) => {
                  const serviceAreas = event.currentTarget.value;
                  setForm((current) => ({
                    ...current,
                    serviceAreas,
                  }));
                }}
                value={form.serviceAreas}
              />
            </div>
            <label className="flex items-center gap-3 text-sm font-medium">
              <input
                checked={form.isAvailable}
                className="size-4 accent-green-700"
                name="is_available"
                onChange={(event) => {
                  const isAvailable = event.currentTarget.checked;
                  setForm((current) => ({
                    ...current,
                    isAvailable,
                  }));
                }}
                type="checkbox"
              />
              Available for service requests
            </label>
          </>
        )}

        {error && (
          <p className="text-sm text-red-700" role="alert">
            {error}
          </p>
        )}
        <button
          className="w-full rounded-xl bg-gray-950 px-4 py-3 text-sm font-semibold text-white hover:bg-gray-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700 disabled:cursor-wait disabled:opacity-60"
          disabled={isSubmitting}
          type="submit"
        >
          {isSubmitting ? "Creating account…" : "Create account"}
        </button>
      </form>
      <p className="mt-6 text-sm text-gray-600">
        Already have an account?{" "}
        <Link className="font-semibold text-green-800 underline" to="/login">
          Log in
        </Link>
      </p>
    </section>
  );
}
