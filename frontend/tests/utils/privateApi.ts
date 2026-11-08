import { AuthService } from "../../src/client"
import { client } from "../../src/client/client.gen"

client.setConfig({
  baseURL: process.env.VITE_API_URL || "http://localhost:8000",
})

export const createUser = async ({
  email,
  password,
}: {
  email: string
  password: string
}) => {
  const response = await AuthService.registerApiV1AuthRegisterPost({
    body: {
      email,
      password,
      full_name: "Test User",
    },
  })
  return response.data
}
