import { toast } from "sonner"

const useCustomToast = () => {
  const showSuccessToast = (description: string) => {
    toast.success("Thành công!", {
      description,
    })
  }

  const showErrorToast = (description: string) => {
    toast.error("Đã xảy ra lỗi!", {
      description,
    })
  }

  return { showSuccessToast, showErrorToast }
}

export default useCustomToast
